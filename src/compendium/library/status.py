"""Whether the site serves a compendium folder, and the address of a file there.

Usage: compendium url [FILE]

Prints the site's address of FILE (default: the compendium folder's home), for the
compendium folder holding FILE or the working directory, when the site serves that
folder. When it is set up for the folder but does not answer, as in an agent's
sandbox that cannot reach it, prints the address and, as an error message, that it
was not checked. Otherwise prints why there is no address and exits non-zero: the
Library does not show FILE, is not running or its port is another compendium
folder's.
"""

import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import unquote

from compendium import config
from compendium.library import service
from compendium.library.addresses import Addresses, folder_key


def info(library: dict) -> dict | str:
    """What the site on site.port says about itself, or why it says nothing."""
    port = library["port"]
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/_library/info", timeout=60) as r:
            i = json.loads(r.read())
            return {k: i[k] for k in ("folder", "address", "pid")}
    except urllib.error.HTTPError as e:
        return f"port {port} answers with status {e.code}: something other than the site uses it"
    except (OSError, ValueError, KeyError, TypeError) as e:
        return f"nothing answers on port {port} ({getattr(e, 'reason', e)})"


def status(data: Path, library: dict) -> tuple[str, str]:
    """("serving", address), or ("off" | "other" | "broken", why)."""
    i, installed = info(library), service.installed()
    if isinstance(i, dict):
        if i["folder"] == folder_key(data):
            if i["address"] != config.address(library):
                return "broken", f"the site was started for the address {i['address']}: run `compendium setup`"
            return "serving", i["address"]
        owner = installed.get(library["port"])
        return "other", another(
            data, library["port"], owner if owner and i["folder"] == folder_key(owner) else "another compendium"
        )
    if library["port"] not in installed:
        ports = [port for port, served in installed.items() if served == data]
        if ports:
            return (
                "broken",
                f"the site is set up on port {ports[0]}, and site.port is now {library['port']}: "
                f'run `compendium setup "{data}"`',
            )
        return (
            "off",
            f'the site is not running (`compendium serve` runs it, and `compendium setup "{data}"` installs it as a service)',
        )
    if installed[library["port"]] != data:
        return "other", another(data, library["port"], installed[library["port"]])
    return "broken", f"the site does not answer: {i}"


def another(data: Path, port: int, owner: Path | str) -> str:
    """That a port is another compendium folder's, and what gives data one of its own."""
    return f'port {port} is for {owner}: give this folder another with `compendium setup "{data}" --port N`'


def main(argv: list[str]) -> None:
    if len(argv) > 1 or (argv and argv[0].startswith("-")):
        sys.exit(__doc__)
    target = Path(argv[0]).expanduser().resolve() if argv else Path.cwd()
    data = config.find(target if target.is_dir() else target.parent)
    if data is None:
        sys.exit(f"{target} is not inside a compendium folder (a folder holding .compendium/)")
    cfg, problems = config.settings(data)
    if problems:
        sys.exit("\n".join(problems))
    state, detail = status(data, cfg["site"])
    if state in ("off", "other"):
        sys.exit(detail)
    rel = target.relative_to(data).as_posix() if target != data else ""
    addresses = Addresses(data)
    address = addresses.checked(rel)
    if address is None:
        place = addresses.place(unquote(addresses.of(rel) or ""))
        if place and place.kind == "clash":
            sys.exit(
                f"{target.with_suffix('.md').name} and {target.with_suffix('.yaml').name} share a name, "
                "so the site shows neither: rename one"
            )
        sys.exit(f"the site shows nothing at {target}")
    if state == "broken":
        print(f"Not checked: {detail}", file=sys.stderr)
    print(config.address(cfg["site"]) + address)
