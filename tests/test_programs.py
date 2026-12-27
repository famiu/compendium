"""Tests of finding programs installed after this process started. The programs and the user's folders are stand-ins."""

import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import ClassVar
from unittest import mock

from compendium import agents, ical, programs
from compendium.library import units

WINDOWS = sys.platform == "win32"


class Installed(unittest.TestCase):
    """Programs in a folder that is not on PATH, which a terminal opened now has on its own."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.bin = self.home / "new folder" / "bin"
        system = os.environ.get("SYSTEMROOT", "") + r"\System32" if WINDOWS else "/nowhere"
        for patch in (mock.patch.dict(os.environ, {"PATH": system}), mock.patch.object(programs, "due", 0.0)):
            patch.start()
            self.addCleanup(patch.stop)

    def install(self, name, code=0):
        self.bin.mkdir(parents=True, exist_ok=True)
        program = self.bin / (name + ".bat" * WINDOWS)
        program.write_text(f"@exit /b {code}\n" if WINDOWS else f"#!/bin/sh\nexit {code}\n", encoding="utf-8")
        program.chmod(0o755)
        return program


class Find(Installed):
    def setUp(self):
        super().setUp()
        self.terminal = mock.Mock(return_value=os.pathsep.join((str(self.bin), "relative", "")))
        self.enterContext(mock.patch.object(programs, "terminal_path", self.terminal))

    def later(self):
        programs.due = 0.0

    def test_gh_is_found_once_installed(self):
        self.assertEqual(ical.gh_state(), "missing")
        self.install("gh", 1)
        self.later()
        self.assertEqual(ical.gh_state(), "signed out")
        self.install("gh")
        self.assertEqual(ical.gh_state(), "ready")

    def test_gh_runs_in_a_server_that_has_not_looked_yet(self):
        self.install("gh")
        self.assertEqual(ical.gh("auth", "token"), "")

    def test_an_agent_is_found_once_installed(self):
        self.assertFalse(agents.status("codex")["installed"])
        self.install("codex")
        self.later()
        self.assertTrue(agents.status("codex")["usable"])

    def test_an_agent_first_looked_for_as_it_starts_has_its_folder_on_path(self):
        self.install("opencode")
        turn = agents.Turn("opencode", self.home, "", None, "", lambda event: None)
        with mock.patch.object(agents.subprocess, "Popen", side_effect=OSError) as started, self.assertRaises(OSError):
            turn.start(None)
        self.assertIn(str(self.bin), started.call_args.kwargs["env"]["PATH"])

    def test_the_folders_are_added_once_and_what_was_there_stays_first(self):
        before = os.environ["PATH"]
        for _ in range(2):
            self.later()
            programs.find("gh")
        self.assertEqual(os.environ["PATH"], before + os.pathsep + str(self.bin))

    def test_a_terminal_is_not_asked_again_at_once_nor_for_what_is_found(self):
        for _ in range(3):
            programs.find("gh")
        self.assertEqual(self.terminal.call_count, 1)
        self.install("gh")
        self.later()
        self.assertTrue(programs.find("gh"))
        self.assertEqual(self.terminal.call_count, 1)


@unittest.skipIf(WINDOWS, "the shells of Linux and macOS")
class Shell(Installed):
    STARTUP: ClassVar[dict] = {"bash": ".bash_profile", "zsh": ".zshrc", "fish": ".config/fish/config.fish"}

    def setUp(self):
        self.shells = {name: found for name in self.STARTUP if (found := shutil.which(name))}
        super().setUp()
        os.environ["PATH"] = "/usr/bin:/bin"
        os.environ |= {"HOME": str(self.home), "ZDOTDIR": str(self.home), "XDG_CONFIG_HOME": str(self.home / ".config")}

    def startup(self, shell, text):
        file = self.home / self.STARTUP[shell]
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
        os.environ["SHELL"] = self.shells[shell]

    def test_a_folder_an_installer_added_to_the_startup_file(self):
        program = self.install("compendium-stand-in")
        for shell in self.shells:
            with self.subTest(shell):
                os.environ["PATH"], programs.due = "/usr/bin:/bin", 0.0
                self.startup(
                    shell,
                    "echo Welcome\n"
                    + (
                        f"set -gx PATH '{self.bin}' $PATH\n" if shell == "fish" else f'export PATH="{self.bin}:$PATH"\n'
                    ),
                )
                self.assertEqual(programs.find("compendium-stand-in"), str(program))

    def test_a_program_the_startup_file_leaves_running_is_not_waited_for(self):
        self.startup("bash", f'sleep 4 &\nexport PATH="{self.bin}"\nPATH=$PATH:/usr/bin:/bin\n')
        began = time.monotonic()
        self.assertIn(str(self.bin), programs.shell_path())
        self.assertLess(time.monotonic() - began, 3)

    def test_a_shell_that_does_not_start_or_hangs(self):
        os.environ["SHELL"] = "/nowhere/sh"
        self.assertEqual(programs.shell_path(), "")
        self.startup("bash", "sleep 30\n")
        with mock.patch.object(programs, "LONGEST", 0.5):
            self.assertEqual(programs.shell_path(), "")

    def test_the_service_keeps_folders_still_to_be_made(self):
        os.environ["PATH"] = f"/usr/bin:relative:{self.bin}"
        self.assertEqual(units.programs(Path("/opt/bin/compendium")), f"/opt/bin:/usr/bin:{self.bin}")


@unittest.skipUnless(WINDOWS, "the registry")
class Registry(Installed):
    KEY = r"Software\compendium-test"

    def test_a_folder_an_installer_added_to_the_users_variables(self):
        import winreg

        program = self.install("compendium-stand-in")
        os.environ["COMPENDIUM_HOME"] = str(self.home)  # as a login sets it, while the other is only in the registry
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self.KEY) as key:
            self.addCleanup(winreg.DeleteKey, winreg.HKEY_CURRENT_USER, self.KEY)
            winreg.SetValueEx(key, "Path", 0, winreg.REG_EXPAND_SZ, r"%Compendium_Test%\bin")
            winreg.SetValueEx(key, "COMPENDIUM_TEST", 0, winreg.REG_EXPAND_SZ, r"%COMPENDIUM_HOME%\new folder")
        with mock.patch.object(programs, "ENVIRONMENT", self.KEY):
            self.assertEqual(Path(programs.find("compendium-stand-in").lower()), Path(str(program).lower()))
            self.assertIn("system32", programs.registry_path().lower())  # from the computer's variables
