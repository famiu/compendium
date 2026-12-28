"""Setup, safe resumption and skill export in a scratch home folder."""

import contextlib
import io
import os
import plistlib
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from compendium import SKILL, config, setup
from compendium.library import launchd, service, startup, units


class Setup(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "home"
        (self.home / ".claude").mkdir(parents=True)
        env = {"HOME": str(self.home), "USERPROFILE": str(self.home), "XDG_CONFIG_HOME": str(self.home / ".config")}
        self.env = mock.patch.dict(os.environ, env)
        self.env.start()
        setup.failed = False

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def run_setup(self, *args: str) -> tuple[int | str, str]:
        out = io.StringIO()
        with (
            contextlib.redirect_stdout(out),
            mock.patch("sys.stdin.isatty", return_value=False),
            mock.patch.object(setup, "input", side_effect=AssertionError("asked"), create=True),
        ):
            try:
                setup.setup_main(list(args))
                code = 0
            except SystemExit as e:
                code = e.code or 0
        setup.failed = False
        return code, out.getvalue()

    @unittest.skipIf(sys.platform == "win32", "setup makes no links on Windows")
    def test_replaces_an_old_link_and_refuses_anything_else(self):
        agents, claude = self.home / ".agents" / "skills", self.home / ".claude" / "skills"
        agents.mkdir(parents=True)
        claude.mkdir(parents=True)
        (agents / "compendium").symlink_to(Path(self.tmp.name) / "old" / "compendium" / "skill")
        (claude / "compendium").mkdir()
        code, out = self.run_setup("--no-service")
        self.assertEqual(code, 1)
        self.assertEqual((agents / "compendium").resolve(), SKILL)
        self.assertTrue((claude / "compendium").is_dir() and not (claude / "compendium").is_symlink())
        self.assertIn("was not put there by Compendium", out)

    def test_the_skill_as_a_copy(self):
        place = self.home / ".agents" / "skills" / "compendium"
        with mock.patch.object(sys, "platform", "win32"):
            self.assertEqual(self.run_setup("--no-service")[0], 0)
            self.assertFalse(place.is_symlink())
            self.assertTrue(setup.installed(place))
            (place / "SKILL.md").write_text("old", encoding="utf-8")
            (place / "gone.md").write_text("old", encoding="utf-8")
            self.assertFalse(setup.installed(place))
            self.assertEqual(self.run_setup("--no-service")[0], 0)
        self.assertTrue(setup.installed(place))
        self.assertFalse((place / "gone.md").exists())
        with contextlib.redirect_stdout(io.StringIO()):
            setup.unlink_skill()
        self.assertFalse(place.exists())

    def test_resuming_setup_preserves_the_record_the_instructions_and_custom_port(self):
        data = Path(self.tmp.name) / "University"
        self.assertEqual(self.run_setup(str(data), "--port", "18999", "--no-service")[0], 0)
        record, instructions = data / "Degree.yaml", data / "AGENTS.md"
        self.assertEqual(instructions.read_text(encoding="utf-8"), setup.AGENTS)
        record.write_text("timezone: UTC\n", encoding="utf-8")
        instructions.write_text("Mine.\n", encoding="utf-8")
        code, out = self.run_setup(str(data), "--no-service")
        self.assertEqual(code, 0, out)
        self.assertEqual(config.settings(data)[0]["site"]["port"], 18999)
        self.assertEqual(record.read_text(encoding="utf-8"), "timezone: UTC\n")
        self.assertEqual(instructions.read_text(encoding="utf-8"), "Mine.\n")

    def services(self, installed: dict[int, Path]):
        """Stand-ins for the machine's services, kept in installed."""

        def apply(exe, data, port):
            installed[port] = data

        for name, stand_in in (
            ("installed", lambda: dict(installed)),
            ("apply", apply),
            ("remove", installed.pop),
            ("unavailable", lambda: None),
        ):
            patch = mock.patch.object(service, name, stand_in)
            patch.start()
            self.addCleanup(patch.stop)
        for patch in (
            mock.patch.object(setup.status, "status", lambda data, site: ("serving", config.address(site))),
            mock.patch.object(setup, "executable", return_value=Path("compendium")),
            mock.patch.object(setup.socket, "create_connection", side_effect=ConnectionRefusedError),
        ):
            patch.start()
            self.addCleanup(patch.stop)

    def test_every_folder_has_a_service_of_its_own(self):
        first, second = Path(self.tmp.name).resolve() / "A", Path(self.tmp.name).resolve() / "B"
        installed: dict[int, Path] = {}
        self.services(installed)
        self.assertEqual(self.run_setup(str(first))[0], 0)
        self.assertIn("http://localhost:8643/", self.run_setup(str(second))[1])
        self.assertEqual(installed, {8642: first, 8643: second})
        self.assertEqual(config.settings(second)[0]["site"]["port"], 8643)
        # Running it again keeps the port, and a port another folder has is refused.
        self.assertEqual(self.run_setup(str(first))[0], 0)
        code, out = self.run_setup(str(second), "--port", "8642")
        self.assertEqual(code, 1)
        self.assertIn(f"port 8642 is for {first}", out)
        self.assertEqual(config.settings(second)[0]["site"]["port"], 8643)
        # A change of port replaces the service, also when setup runs for every folder.
        config.set_port(second, 8700)
        self.assertEqual(self.run_setup()[0], 0)
        self.assertEqual(installed, {8642: first, 8700: second})
        self.assertEqual(self.run_setup(str(second), "--no-service")[0], 0)
        self.assertEqual(installed, {8642: first})
        self.run_setup("--no-service")
        self.assertEqual(installed, {})

    def test_the_service_of_a_moved_folder_goes(self):
        old, new = Path(self.tmp.name).resolve() / "Old", Path(self.tmp.name).resolve() / "New"
        installed: dict[int, Path] = {}
        self.services(installed)
        self.run_setup(str(old))
        old.rename(new)
        self.assertIn(f"is gone: {old}", self.run_setup()[1])
        self.assertEqual(installed, {})
        self.assertEqual(self.run_setup(str(new))[0], 0)
        self.assertEqual(installed, {8642: new})


class Services(unittest.TestCase):
    """What each system is told to start, and the compendium folders read back from it."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.folders = {8642: self.home / 'My "100%" University', 8650: self.home / "Other"}

    def test_systemd(self):
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": str(self.home)}):
            self.assertEqual(units.installed(), {})
            units.folder().mkdir(parents=True)
            for port, data in self.folders.items():
                units.unit(port, "service").write_text(
                    units.service_text(Path("/bin/compendium"), data, port), encoding="utf-8"
                )
            self.assertEqual(units.installed(), self.folders)

    def test_launchd(self):
        with mock.patch.object(launchd, "folder", return_value=self.home):
            self.assertEqual(launchd.installed(), {})
            for port, data in self.folders.items():
                launchd.plist(port).write_bytes(launchd.content(Path("/bin/compendium"), data, port))
            self.assertEqual(launchd.installed(), self.folders)
            self.assertEqual(
                plistlib.loads(launchd.plist(8642).read_bytes())["ProgramArguments"][0], str(Path("/bin/compendium"))
            )

    @unittest.skipUnless(sys.platform == "win32", "reads the Windows registry")
    def test_windows(self):
        import subprocess
        import winreg

        with mock.patch.object(startup, "KEY", r"Software\compendium-test"):
            self.assertEqual(startup.installed(), {})
            self.addCleanup(winreg.DeleteKey, winreg.HKEY_CURRENT_USER, startup.KEY)
            folders = {8642: Path(r"C:\University"), 8650: Path(r"C:\My University")}
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, startup.KEY) as key:
                for port, data in folders.items():
                    winreg.SetValueEx(
                        key, startup.name(port), 0, winreg.REG_SZ, subprocess.list2cmdline(startup.command(data, port))
                    )
            self.assertEqual(startup.installed(), folders)


class Export(unittest.TestCase):
    def test_zip_holds_the_skill_in_a_folder_named_as_the_skill(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "skill.zip"
            setup.export_skill(out)
            with zipfile.ZipFile(out) as z:
                names = z.namelist()
                head = z.read("compendium/SKILL.md").decode().split("\n---\n", 1)[0]
        self.assertIn("name: compendium", head)
        self.assertTrue(all(n.startswith("compendium/") for n in names))
        self.assertIn("compendium/references/document-format.md", names)
        self.assertFalse(any("__pycache__" in n for n in names))
        expected = {
            f"compendium/{p.relative_to(SKILL).as_posix()}"
            for p in SKILL.rglob("*")
            if p.is_file() and "__pycache__" not in p.parts
        }
        self.assertEqual(set(names), expected)
