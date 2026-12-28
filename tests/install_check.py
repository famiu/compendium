"""Install the package on this machine as a student's agent does, from a release: set up a
compendium folder, use its Library as the system runs it, upgrade to the next release, then
remove everything. It replaces an installation the machine has, so it runs only on a
machine made for tests, where CI is set.

The releases are built here and served at a link that leads to the latest one, as GitHub's
releases/latest/download/compendium.tar.gz does.

Usage: CI=1 uv run --no-project tests/install_check.py
"""

import hashlib
import http.server
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import ClassVar

CLONE = Path(__file__).resolve().parents[1]
NEXT = "999.0"


def run(*args, cwd: Path | None = None, fails: bool = False) -> str:
    args = list(map(str, args))
    print("$", " ".join(args), flush=True)
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8")
    print(r.stdout + r.stderr, flush=True)
    assert (r.returncode != 0) == fails, f"exit status {r.returncode}"
    return r.stdout


def get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read()


def build(source: Path) -> bytes:
    with tempfile.TemporaryDirectory() as out:
        run("uv", "build", "--sdist", "--out-dir", out, source)
        return next(Path(out).glob("*.tar.gz")).read_bytes()


def next_release(release: bytes) -> bytes:
    """The same package as a later version."""
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "release.tar.gz"
        archive.write_bytes(release)
        with tarfile.open(archive) as t:
            t.extractall(tmp, filter="data")
        project = next(Path(tmp).glob("compendium-*")) / "pyproject.toml"
        text = project.read_text(encoding="utf-8")
        project.write_text(
            re.sub(r'^version = ".*"$', f'version = "{NEXT}"', text, flags=re.MULTILINE), encoding="utf-8"
        )
        return build(project.parent)


class Releases(http.server.BaseHTTPRequestHandler):
    """GitHub's links to a release's file: a redirect to the latest release's, which has an ETag."""

    files: ClassVar[list[bytes]] = []

    def do_GET(self):
        if self.path == "/releases/latest/download/compendium.tar.gz":
            self.send_response(302)
            self.send_header("Location", f"/releases/download/{len(self.files)}/compendium.tar.gz")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        data = self.files[int(self.path.split("/")[3]) - 1]
        tag = f'"{hashlib.sha256(data).hexdigest()}"'
        same = self.headers.get("If-None-Match") == tag
        self.send_response(304 if same else 200)
        self.send_header("ETag", tag)
        self.send_header("Content-Length", "0" if same else str(len(data)))
        self.end_headers()
        if not same:
            self.wfile.write(data)

    def log_message(self, format, *args):  # noqa: A002
        pass


def main() -> None:
    if not os.environ.get("CI"):
        sys.exit(__doc__)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Releases)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    link = f"http://127.0.0.1:{server.server_port}/releases/latest/download/compendium.tar.gz"
    Releases.files.append(build(CLONE))

    data = Path(tempfile.mkdtemp()).resolve() / "My University"
    run("uv", "tool", "install", "--force", link)
    # The installed command, not one of this project's environment.
    os.environ["PATH"] = run("uv", "tool", "dir", "--bin").strip() + os.pathsep + os.environ["PATH"]
    assert "site-packages" in run("compendium", "skill-path")
    said = run("compendium", "setup", data, "--port", 8655, "--no-input")
    assert "Site: http://localhost:8655/" in said, said
    url = run("compendium", "url", cwd=data).strip()
    assert url == "http://localhost:8655/", url
    assert b"<html" in get(url)
    skill = Path.home() / ".agents" / "skills" / "compendium" / "SKILL.md"
    assert skill.is_file()

    # A change of port and address takes effect when setup runs again.
    config = data / ".compendium" / "config.yaml"
    config.write_text("site:\n  port: 8656\n  address: http://compendium.localhost:8656\n", encoding="utf-8")
    said = run("compendium", "setup", "--no-input")
    assert "Site: http://compendium.localhost:8656/" in said, said
    try:
        get("http://127.0.0.1:8655/_library/info")
        raise AssertionError("the Library still answers on its old port")
    except urllib.error.URLError:
        pass
    said = run("compendium", "doctor", cwd=data, fails=True)  # it has no Degree.yaml yet
    assert "serves this folder" in said and "FAIL  skill" not in said, said

    # Upgrading does nothing until there is a new release, then installs it.
    before = run("compendium", "--version")
    upgrade()
    assert run("compendium", "--version") == before
    Releases.files.append(next_release(Releases.files[0]))
    upgrade()
    assert run("compendium", "--version").strip() == f"compendium {NEXT}"
    said = run("compendium", "doctor", cwd=data, fails=True)
    assert "serves this folder" in said and "FAIL  skill" not in said, said

    # A second compendium folder has a service of its own, and both survive the next setup.
    other = data.parent / "Other"
    run("compendium", "setup", other, "--port", 8657, "--no-input")
    run("compendium", "setup", "--no-input")
    for folder, port in ((data, 8656), (other, 8657)):
        assert (
            json.loads(get(f"http://127.0.0.1:{port}/_library/info"))["folder"]
            == hashlib.sha256(str(folder).encode()).hexdigest()
        )

    run("compendium", "uninstall")
    time.sleep(1)
    for port in (8656, 8657):
        try:
            get(f"http://127.0.0.1:{port}/_library/info")
            raise AssertionError("the Library still answers once removed")
        except urllib.error.URLError:
            pass
    assert not skill.exists()
    assert config.is_file()
    run("uv", "tool", "uninstall", "compendium")
    print("ok")


def upgrade() -> None:
    if sys.platform != "win32":
        run("compendium", "upgrade")
        return
    # A running program cannot be replaced on Windows, so it says what to run instead.
    print("$ compendium upgrade", flush=True)
    said = subprocess.run(["compendium", "upgrade"], capture_output=True, text=True, encoding="utf-8").stderr
    commands = [line.split() for line in said.splitlines() if line.startswith("  ")]
    assert commands == [["uv", "tool", "upgrade", "compendium"], ["compendium", "setup"]], said
    for command in commands:
        run(*command)


if __name__ == "__main__":
    main()
