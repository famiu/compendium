"""The password of a compendium's site, which is optional: each browser is asked for it once.

Usage: compendium password --remove

Removes the password of the compendium holding the working directory, for when it is
forgotten. The site then opens without asking for one, also while it is running. A
password is set and changed on the site, under Settings.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import sys
import tempfile
import threading
import time
import unicodedata
from collections import Counter
from contextlib import contextmanager
from functools import cache
from pathlib import Path
from typing import NamedTuple
from urllib.parse import parse_qsl, urlsplit

from compendium import agents, config
from compendium.library import ask
from compendium.library.addresses import SETTINGS, inside
from compendium.library.forms import Refused
from compendium.library.views import FONT_PREFIX, esc, fill, fonts_css, part, styles

TITLE = "Password"
ADDRESS = SETTINGS + "/password"
SIGN_IN = "/_library/sign-in"
SIGN_OUT = "/_library/sign-out"
FILE = Path(agents.LOGIN) / "password.json"  # in the compendium folder
FONTS = (
    "ibm-plex-sans-latin-wght-normal",
    "ibm-plex-sans-latin-ext-wght-normal",
    "ibm-plex-sans-greek-wght-normal",
    "jetbrains-mono-latin-wght-normal",
)  # those of the sign-in page
SCRYPT = {"n": 2**15, "r": 8, "p": 3, "maxmem": 64 << 20}  # 32 MB and about a quarter of a second
SHORTEST, LONGEST = 8, 1000  # characters
AGE = 365 * 86400  # seconds a browser stays signed in
WAIT = 1  # seconds a wrong password takes
MAX_BODY = 64 << 10  # bytes of a request without a session that are read
READ_SECONDS = 10  # how long they may take to arrive
QUEUE, EACH, PATIENCE = (
    20,
    5,
    30,
)  # passwords that wait to be checked, how many of them from one device, and for how many seconds
WRONG = "Wrong password."
BUSY = "Too many tries at once. Wait a few seconds and try again."
SIGNED_OUT = "You are signed out. Reload the page to sign in again."


# ---------------------------------------------------------------- what is kept


class Password(NamedTuple):
    salt: bytes
    hash: bytes
    key: bytes  # signs the sessions
    ended: frozenset[str] = frozenset()  # the sessions signed out of before their year was over


one_at_a_time = threading.Lock()  # Windows neither replaces nor removes a file while it is open
changes = threading.RLock()  # held from reading what is kept until it is changed


def patiently(change):
    """Does what changes the file, again for a while where another program has it open."""
    for left in range(20, -1, -1):
        try:
            with one_at_a_time:
                return change()
        except PermissionError:
            if os.name != "nt" or not left:
                raise
            time.sleep(0.1)


def read(data: Path) -> Password | None:
    """The password as it is kept, None without one. A file that does not read fits no password and
    no session, so that the site stays closed until it is removed."""
    try:
        with one_at_a_time:
            raw = (data / FILE).read_bytes()
        kept = json.loads(raw)
        found = [base64.b64decode(kept[k], validate=True) for k in ("salt", "hash", "key")]
        if all(found):
            return Password(*found, frozenset(kept.get("ended", ())))
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        pass
    return Password(b"", b"", secrets.token_bytes(32))


def hashed(password: str, salt: bytes) -> bytes:
    # The same letters can be typed as other characters on another system.
    return hashlib.scrypt(unicodedata.normalize("NFKC", password).encode("utf-8", "surrogatepass"), salt=salt, **SCRYPT)


def write(data: Path, password: str) -> None:
    """Keep a password, with a new key: every browser is signed out."""
    path = data / FILE
    if not inside(data, path):
        raise Refused("The password must stay in your compendium.")
    path.parent.mkdir(parents=True, exist_ok=True)
    for name in (
        ".gitignore",
        ".ignore",
    ):  # private, in a compendium folder kept with git, and where an agent searches it
        (path.parent / name).write_text("*\n", encoding="utf-8")
    salt = secrets.token_bytes(16)
    keep(path, Password(salt, hashed(password, salt), secrets.token_bytes(32)))


def keep(path: Path, kept: Password) -> None:
    fd, new = tempfile.mkstemp(".part", ".", path.parent)  # only its owner can read it
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            text = {k: base64.b64encode(getattr(kept, k)).decode() for k in ("salt", "hash", "key")}
            json.dump(text | ({"ended": sorted(kept.ended)} if kept.ended else {}), f)
        with changes:
            patiently(lambda: Path(new).replace(path))
    except BaseException:
        Path(new).unlink(missing_ok=True)
        raise


def remove(data: Path) -> bool:
    """Whether there was a password to remove."""
    try:
        with changes:
            patiently((data / FILE).unlink)
    except (FileNotFoundError, NotADirectoryError):
        return False
    return True


# ---------------------------------------------------------------- trying a password


class SignedOut(Exception):
    """A request whose session ended before all of it had arrived."""


class Busy(Refused):
    """Too many passwords wait to be checked."""


class Tries:
    """One password is checked at a time, and a limited number wait for it."""

    def __init__(self) -> None:
        self.checking, self.count, self.waiting = threading.Lock(), threading.Lock(), Counter()

    @contextmanager
    def one(self, device: str):
        with self.count:
            if self.waiting.total() >= QUEUE or self.waiting[device] >= EACH:
                raise Busy(BUSY)
            self.waiting[device] += 1
        try:
            if not self.checking.acquire(timeout=PATIENCE):
                raise Busy(BUSY)
            try:
                yield
            finally:
                self.checking.release()
        finally:
            with self.count:
                self.waiting[device] -= 1
                self.waiting += Counter()  # leaves out those at none


# Those who are signed in wait for none of the others.
signing_in, changing = Tries(), Tries()


def check(kept: Password | None, password) -> None:
    """Raises Refused, after a wait, unless this is the password. For use in Tries.one()."""
    if kept and not (
        isinstance(password, str)
        and len(password) <= LONGEST
        and hmac.compare_digest(hashed(password, kept.salt), kept.hash)
    ):
        time.sleep(WAIT)
        raise Refused(WRONG, "current")


# ---------------------------------------------------------------- sessions


def cookie_name(lib) -> str:
    return f"compendium-{lib.dataset}"  # browsers send a cookie to every port of a host


def signature(lib, kept: Password, session: str) -> str:
    return hmac.new(kept.key, f"{lib.dataset}.{session}".encode(), "sha256").hexdigest()


def set_cookie(lib, value: str, age: int) -> dict[str, str]:
    return {
        "Set-Cookie": f"{cookie_name(lib)}={value}; Path=/; Max-Age={age}; HttpOnly; SameSite=Lax"
        + "; Secure" * lib.address.startswith("https:")
    }


def cookie(lib) -> dict[str, str]:
    """The header that signs a browser in, or without a password takes its session away."""
    kept = read(lib.data)
    if kept is None:
        return set_cookie(lib, "", 0)
    session = f"{int(time.time()) + AGE}.{secrets.token_hex(8)}"  # when it ends, and what tells it from others
    return set_cookie(lib, f"{session}.{signature(lib, kept, session)}", AGE)


def lasts(session: str) -> bool:
    return int(session.partition(".")[0]) > time.time()


def sessions(lib, headers, kept: Password) -> set[str]:
    """The sessions a request has."""
    found = set()
    for pair in (headers.get("Cookie") or "").split(";"):
        name, _, value = pair.strip().partition("=")
        session, _, signed = value.rpartition(".")
        if (
            name == cookie_name(lib)
            and hmac.compare_digest(signed.encode("utf-8", "replace"), signature(lib, kept, session).encode())
            and session not in kept.ended
            and lasts(session)
        ):
            found.add(session)
    return found


def signed_in(lib, headers, kept: Password | None = None) -> bool:
    """Whether a request may see the site: it has a session, or there is no password."""
    kept = kept or read(lib.data)
    return kept is None or bool(sessions(lib, headers, kept))


# ---------------------------------------------------------------- the requests


def gate(lib, request, path: str, info: str) -> tuple[int, dict[str, str], bytes] | None:
    """The reply to a request (server.Handler) for path, decoded, that has no session, or that signs in;
    None for one that may go on. Without a session only the sign-in page's fonts and what the tools ask
    the server about itself, at info, are open."""
    signs_in = path == SIGN_IN and request.command == "POST"
    kept = read(lib.data)
    if not signs_in and (kept is None or signed_in(lib, request.headers, kept)):
        return None
    if request.command == "POST":
        request.close_connection = True
        request.connection.settimeout(READ_SECONDS)
        body = request.rfile.read(request.length) if request.length <= MAX_BODY else b""
        return (
            sign_in(lib, request.headers, body, request.client_address[0])
            if signs_in
            else lib.reply(401, {"error": SIGNED_OUT})
        )
    if path in {f"{FONT_PREFIX}{name}.woff2" for name in FONTS}:
        return None
    if request.path == info and urlsplit(f"//{request.headers.get('Host') or ''}").hostname == "127.0.0.1":
        return None
    asks = dict(parse_qsl(urlsplit(request.path).query))
    if (path.startswith(ask.PREFIX) and path != ask.PREFIX + "open") or "suggest" in asks or "figure" in asks:
        return lib.reply(401, {"error": SIGNED_OUT})
    return lib.html(401, page(lib))


def sign_in(lib, headers, body: bytes, device: str) -> tuple[int, dict[str, str], bytes]:
    """The reply to the sign-in page, which then loads the address it stands at again."""
    if not lib.own(headers) or headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
        return lib.reply(403, {"error": "Only Compendium's own pages can sign in."})
    try:
        password = json.loads(body)["password"]
    except (ValueError, KeyError, TypeError, RecursionError):
        return lib.reply(400, {"error": "Compendium couldn’t read the request."})
    try:
        with signing_in.one(device):
            check(read(lib.data), password)
            signed = cookie(lib)
    except Refused as e:
        return lib.reply(429 if isinstance(e, Busy) else 401, {"error": str(e)})
    status, about, reply = lib.reply(200, {})
    return status, about | signed, reply


def sign_out(lib, headers) -> tuple[int, dict[str, str], bytes]:
    """End the session of a request, also for a copy of its cookie. The browser forgets the cookie and the
    images it has kept of the site."""
    with changes:
        kept = read(lib.data)
        if kept and (ended := sessions(lib, headers, kept)):
            keep(lib.data / FILE, kept._replace(ended=ended | {s for s in kept.ended if lasts(s)}))
    status, about, reply = lib.reply(200, {})
    return status, about | set_cookie(lib, "", 0) | {"Clear-Site-Data": '"cache"'}, reply


@cache
def fonts() -> str:
    return "\n".join(line for line in fonts_css().splitlines() if any(name + ".woff2" in line for name in FONTS))


def page(lib) -> str:
    """The sign-in page, which stands at whatever address was asked for."""
    return fill(
        "sign-in.html",
        styles() | {"FONTS_CSS": fonts(), "NAME": esc(config.site(lib.data)["name"]), "LOCK": LOCK, "SIGN_IN": SIGN_IN},
    )


# ---------------------------------------------------------------- in Settings


def drawn(shapes: str, size: int = 16, stroke: float = 1.4) -> str:
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="{stroke}" '
        f'stroke-linecap="round" stroke-linejoin="round">{shapes}</svg>'
    )


LOCK = drawn('<rect x="3.5" y="7" width="9" height="6.5" rx="1.2"/><path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2"/>')
NOT_NEEDED = (
    (
        "you’re the only one who uses this computer",
        '<circle cx="8" cy="5.5" r="2.5"/><path d="M3.5 13.5a4.5 4.5 0 0 1 9 0"/>',
    ),
    (
        "you only open Compendium on it",
        '<rect x="2" y="3" width="12" height="8" rx="1"/><path d="M8 11v2.5M5.5 13.5h5"/>',
    ),
)
NEEDED = (
    (
        "other people have their own accounts on this computer",
        '<circle cx="6" cy="5.5" r="2.5"/><path d="M1.5 13.5a4.5 4.5 0 0 1 9 0M10.5 3.2a2.4 2.4 0 0 1 0 4.6M12 9.8a4.4 4.4 0 0 1 2.5 3.7"/>',
    ),
    (
        "you’ve made Compendium reachable from other devices",
        '<rect x="4.5" y="1.5" width="7" height="13" rx="1.5"/><path d="M7.5 12h1"/>',
    ),
)


def field(label: str, name: str, note: str = "") -> str:
    new = name != "current"
    return (
        f'<label class="field"><span>{label}</span><input class="input" type="password" name="{name}" required maxlength="{LONGEST}" '
        f'autocomplete="{"new" if new else "current"}-password"{f' minlength="{SHORTEST}"' if new else ""}>{f"<small>{note}</small>" if note else ""}</label>'
    )


def summary(lib) -> str:
    return "On" if read(lib.data) else "Off"


def lead(lib) -> str:
    return "Each browser stays signed in for up to a year." if read(lib.data) else ""


def form(lib) -> str:
    style = f"<style>\n{part('password.css')}\n</style>"
    chosen = field("New password", "new", f"At least {SHORTEST} characters") + field("Confirm password", "again")
    if read(lib.data):
        return (
            f'{style}<form class="panel" method="post" data-post="{ADDRESS}"><div class="stacked">{field("Current password", "current")}{chosen}</div>'
            '<div class="form-foot"><p>This signs you out of other sessions.</p><button type="button" class="btn" id="remove-password">Remove password</button>'
            '<button class="btn btn-primary">Change password</button></div></form>'
        )

    def reasons(title: str, listed) -> str:
        return f"<div><h2>{title}</h2><ul>{''.join(f'<li>{drawn(d, 18, 1.3)}<span>{text}</span></li>' for text, d in listed)}</ul></div>"

    about = drawn('<circle cx="8" cy="8" r="6"/><path d="M8 7.5V11M8 5v.2"/>', 16, 1.3)
    return (
        f'{style}<form class="panel" method="post" data-post="{ADDRESS}"><div class="sides reasons">{reasons("You don’t need one if", NOT_NEEDED)}{reasons("Set one if", NEEDED)}</div>'
        f'<div class="sides chosen">{chosen}</div><p class="still">{about}Anyone with access to your user account can still open your files.</p>'
        f'<div class="form-foot"><button class="btn btn-primary">{LOCK} Set password</button></div></form>'
    )


def script() -> str:
    return part("password.js")


def save(lib, sent: dict) -> dict:
    """Set, change or remove the password, and the reply. Raises Refused."""
    new, removes = sent.get("new"), sent.get("remove") is True
    if not removes:
        if not isinstance(new, str) or len(new) > LONGEST:
            raise Refused("Compendium couldn’t read the request.")
        if len(new) < SHORTEST:
            raise Refused(f"The new password needs at least {SHORTEST} characters.", "new")
        if new != sent.get("again"):
            raise Refused("Passwords don’t match.", "again")
    with changing.one(""):
        kept = read(lib.data)
        check(kept, sent.get("current"))
        if removes:
            remove(lib.data)
        else:
            write(lib.data, new)
    return {"go": SETTINGS} if kept and not removes else {}


def main(argv: list[str]) -> None:
    if argv != ["--remove"]:
        sys.exit(__doc__.strip())
    print(
        "The password is removed. The site opens without asking for one."
        if remove(config.folder(None))
        else "This compendium has no password."
    )
