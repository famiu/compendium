"""Tests of the site's password, over HTTP: what is closed without a session, signing in, and setting, changing and removing it."""

import http.client
import inspect
import json
import os
import re
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from compendium import agents, config, dates
from compendium.library import ask, login, server
from compendium.library.addresses import Addresses
from compendium.library.views import FONT_PREFIX

SECRET = "Correct horse é"
TERM = "Terms/01. Fall 2030"
FILES = {
    f"{TERM}/Term.yaml": "term: Fall 2030\ncourses: {}\n",
    f"{TERM}/Chemistry/Course.md": "# Chemistry\nZEBRA\n",
    f"{TERM}/Chemistry/Class Notes/Originals/2030-10-02.pdf": "%PDF-1.4 ZEBRA",
    f"{TERM}/Chemistry/Class Notes/Transcribed/2030-10-02.md": "---\ntitle: ZEBRA\n---\nZEBRA\n",
    f"{TERM}/Chemistry/Practice/2030-10-02 Rates.md": "ZEBRA",
    f"{TERM}/Chemistry/Practice/2030-10-02 Quiz.yaml": "version: 2\ntitle: ZEBRA\n",
    f"{TERM}/Chemistry/Materials/Originals/Slides.pdf": "%PDF-1.4 ZEBRA",
    f"{TERM}/Chemistry/Materials/Transcribed/Slides.md": "ZEBRA",
    "Inbox/ZEBRA.txt": "ZEBRA",
    "Curriculum.yaml": "{}\n",
}


class Site(unittest.TestCase):
    """A server for a compendium of made-up coursework."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = (Path(tmp.name) / "University").resolve()
        for rel, text in FILES.items():
            (self.data / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.data / rel).write_text(text, encoding="utf-8")
        config.init(self.data)
        self.addCleanup(dates.use, self.data)
        self.enterContext(mock.patch.object(login, "WAIT", 0.01))
        self.enterContext(mock.patch.object(login, "SCRYPT", {"n": 16, "r": 1, "p": 1}))
        self.lib, self.port = self.serve(self.data)
        self.cookie = ""

    def serve(self, data):
        handler = type("Quiet", (server.Handler,), {"log_message": lambda *a: None})
        srv = server.Server(("127.0.0.1", 0), handler)
        handler.library = server.Library(
            data, data.parent / f"cache-{data.name}", f"http://localhost:{srv.server_port}"
        )
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return handler.library, srv.server_port

    def ask(self, path, method="GET", body=None, cookie=None, port=None, **headers):
        """Status, headers and body of a request, as the browser signed in here sends it."""
        port = port or self.port
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
        self.addCleanup(c.close)
        sent = {"Host": f"localhost:{port}"}
        if method == "POST":
            sent |= {"Origin": f"http://localhost:{port}", "Content-Type": "application/json"}
        if cookie := self.cookie if cookie is None else cookie:
            sent["Cookie"] = cookie
        c.request(
            method,
            path,
            body if body is None or isinstance(body, bytes) else json.dumps(body),
            sent | {k.replace("_", "-"): v for k, v in headers.items()},
        )
        r = c.getresponse()
        return r.status, r.headers, r.read()

    def settings(self, **sent):
        """What Settings sends, as this browser, which takes the cookie that comes back."""
        status, headers, body = self.ask(login.ADDRESS, "POST", sent)
        self.taken(headers)
        return status, json.loads(body)

    def sign_in(self, password=SECRET):
        status, headers, body = self.ask(login.SIGN_IN, "POST", {"password": password}, cookie="")
        self.taken(headers)
        return status, json.loads(body)

    def taken(self, headers):
        if set_cookie := headers.get("Set-Cookie"):
            self.set_cookie, self.cookie = set_cookie, set_cookie.split(";")[0]

    def set_password(self):
        self.assertEqual(self.settings(new=SECRET, again=SECRET), (200, {}))

    def is_open(self, cookie=None):
        return self.ask("/settings", cookie=cookie)[0] == 200


class Closed(Site):
    def addresses(self):
        """Every address the server has: those its code names, and each page and file of the compendium."""
        code = inspect.getsource(server)
        named = {
            v for m in (server, login) for v in vars(m).values() if isinstance(v, str) and re.fullmatch(r"/[\w/.-]*", v)
        }
        named |= {ask.PREFIX + name for name in re.findall(r'ask\.PREFIX \+ "([\w/]+)"', code)} | {
            f"/settings/{key}" for key in ("studies", "study", "password", "other")
        }
        named |= {ask.PREFIX + name for name in re.findall(r'action == "(\w+)"', inspect.getsource(ask))} | {
            "/",
            "/nothing",
            FONT_PREFIX + "stix-two-math.woff2",
            *server.SCRIPTS,
        }
        self.assertLessEqual(
            {
                "/inbox",
                "/reports",
                "/degree",
                "/degree/plan",
                "/search",
                server.INFO,
                ask.PREFIX + "events",
                ask.PREFIX + "attach",
                ask.PREFIX + "photo",
                ask.PREFIX + "open",
                ask.PREFIX + "send",
            },
            named,
        )
        all_of = Addresses(self.data)
        files = [a for rel in FILES if (a := all_of.of(rel))]
        self.assertGreater(len(files), 5)
        term = all_of.visible[0]
        files += [f"/{term.slug}/", term.course_href("Chemistry")]
        extra = ("?raw", "?download", "?thumb", "?page=1", "?figure=x", "?suggest=1", "?c=x", "?file=Inbox/ZEBRA.txt")
        return (
            sorted(named)
            + files
            + [a + q for a in [*files, "/search", "/inbox", ask.PREFIX + "open", ask.PREFIX + "events"] for q in extra]
        )

    def test_everything_needs_a_session(self):
        self.set_password()
        reached = []
        for owner, names in (
            (server.Library, ("route", "post", "add", "attach", "add_photo")),
            (server.Handler, ("events",)),
        ):
            for name in names:
                self.enterContext(mock.patch.object(owner, name, lambda self, *a, name=name: reached.append(name)))
        before = {p: p.read_bytes() for p in self.data.rglob("*") if p.is_file()}
        for path in self.addresses():
            if path == login.SIGN_IN:
                continue
            for method in ("GET", "HEAD", "POST"):
                with self.subTest(method=method, path=path):
                    status, headers, body = self.ask(path, method, {} if method == "POST" else None, cookie="")
                    self.assertEqual((status, reached), (401, []))
                    self.assertNotIn(b"ZEBRA", body)
                    self.assertEqual(headers["Cache-Control"], "no-store")
                    if method == "POST":
                        self.assertIn("error", json.loads(body))
                    elif method == "GET" and headers["Content-Type"].startswith("text/html"):
                        self.assertIn(b"<h1>University</h1>", body)
                    elif method == "GET":
                        self.assertEqual(json.loads(body), {"error": login.SIGNED_OUT})
        self.assertEqual({p: p.read_bytes() for p in self.data.rglob("*") if p.is_file()}, before)

    def test_other_methods_are_unknown(self):
        self.set_password()
        for method in ("PUT", "DELETE", "OPTIONS", "PATCH"):
            self.assertEqual(self.ask("/", method, cookie="")[0], 501)

    def test_what_asks_from_a_page_gets_json(self):
        self.set_password()
        for path, kind in (
            (ask.PREFIX + "conversations", "application/json"),
            (ask.PREFIX + "events", "application/json"),
            ("/search?suggest=1&q=a", "application/json"),
            ("/x?figure=1", "application/json"),
            ("/search?q=a", "text/html"),
            (ask.PREFIX + "open?file=a", "text/html"),
        ):
            self.assertTrue(self.ask(path, cookie="")[1]["Content-Type"].startswith(kind), path)

    def test_a_file_sent_is_not_kept(self):
        self.set_password()
        for path in ("/inbox?file=new.txt", ask.PREFIX + "attach?file=new.txt", ask.PREFIX + "photo"):
            self.assertEqual(self.ask(path, "POST", b"x" * 50_000, cookie="")[0], 401)
        self.assertEqual(list(self.data.rglob("new.txt")) + list(self.data.rglob("*.part")), [])

    def test_the_sign_in_page_has_what_it_needs(self):
        self.set_password()
        page = self.ask("/", cookie="")[2].decode()
        fonts = set(re.findall(r'url\("(/_library/fonts/[^"]+)"', page))
        self.assertEqual(len(fonts), len(login.FONTS))
        for font in fonts:
            self.assertEqual(self.ask(font, cookie="")[0], 200)
            self.assertEqual(self.ask(font.removesuffix(".woff2"), cookie="")[0], 401)
        self.assertEqual(set(re.findall(r'(?:src|href)="(/[^"]*)"', page)), set())
        self.assertNotIn(str(self.data), page)

    def test_the_tools_can_ask_what_is_served(self):
        self.set_password()
        status, _, body = self.ask(server.INFO, cookie="", Host="127.0.0.1")
        self.assertEqual((status, set(json.loads(body))), (200, {"folder", "address", "pid"}))
        self.assertNotIn(self.data.name.encode(), body)
        self.assertEqual(self.ask(server.INFO, "POST", {}, cookie="", Host="127.0.0.1")[0], 401)
        for path in ("/", server.INFO + "?x", "/_library//info", "/inbox"):
            self.assertEqual(self.ask(path, cookie="", Host="127.0.0.1")[0], 421, path)

    def test_only_its_own_address_and_pages(self):
        self.set_password()
        self.assertEqual(self.ask("/", Host="example.org")[0], 421)
        for headers in (
            {"Origin": "http://example.org"},
            {"Origin": f"http://localhost:{self.port + 1}"},
            {"Content_Type": "text/plain"},
        ):
            status, back, _ = self.ask(login.SIGN_IN, "POST", {"password": SECRET}, cookie="", **headers)
            self.assertEqual((status, back["Set-Cookie"]), (403, None))
        self.assertEqual(self.ask(login.SIGN_IN, "POST", {"password": SECRET}, cookie="", Host="example.org")[0], 421)


class Connections(Site):
    def raw(self, sent: bytes) -> bytes:
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as s:
            s.sendall(sent)
            return b"".join(iter(lambda: s.recv(65536), b""))

    def head(self, method="GET", *more):
        return "\r\n".join((f"{method} / HTTP/1.1", f"Host: localhost:{self.port}", *more, "", "")).encode()

    def test_a_body_is_never_the_next_request(self):
        self.set_password()
        hidden = self.head()
        for sent in (
            self.head("GET", f"Content-Length: {len(hidden)}"),
            self.head("HEAD", f"Content-Length: {len(hidden)}"),
            self.head("GET", "Transfer-Encoding: chunked"),
            self.head("POST", "Transfer-Encoding: chunked"),
            self.head("POST", "Content-Length: 0", f"Content-Length: {len(hidden)}"),
        ):
            back = self.raw(sent + hidden)
            self.assertEqual((back.count(b"HTTP/1.1 "), back.count(b"Connection: close")), (1, 1), sent)

    def test_what_is_no_request_tells_nothing(self):
        self.set_password()
        for length in ("abc", "-1", "9" * 5000, "1_0"):
            back = self.raw(self.head("POST", f"Content-Length: {length}"))
            self.assertTrue(back.startswith(b"HTTP/1.1 400 "), length)
        self.assertEqual(self.ask(login.SIGN_IN, "POST", b"[" * 60_000, cookie="")[0], 400)
        with mock.patch.object(login, "page", side_effect=ValueError("ZEBRA")), mock.patch("traceback.print_exc"):
            status, _, body = self.ask("/", cookie="")
        self.assertEqual((status, b"ZEBRA" in body or b"Traceback" in body), (500, False))

    def test_a_session_that_ends_while_a_request_arrives(self):
        self.set_password()
        for path in (ask.PREFIX + "send", "/inbox?file=new.txt", ask.PREFIX + "attach?file=new.txt"):
            with socket.create_connection(("127.0.0.1", self.port), timeout=5) as s:
                s.sendall(
                    "\r\n".join(
                        (
                            f"POST {path} HTTP/1.1",
                            f"Host: localhost:{self.port}",
                            f"Origin: http://localhost:{self.port}",
                            "Content-Type: application/json",
                            f"Cookie: {self.cookie}",
                            "Content-Length: 4",
                            "Connection: close",
                            "",
                            "ab",
                        )
                    ).encode()
                )
                time.sleep(0.2)
                login.write(self.data, SECRET + "2")
                s.sendall(b"cd")
                self.assertTrue(b"".join(iter(lambda: s.recv(65536), b"")).startswith(b"HTTP/1.1 401 "), path)
            self.cookie = login.cookie(self.lib)["Set-Cookie"].split(";")[0]
        self.assertEqual(list(self.data.rglob("new.txt")) + list(self.data.rglob("*.part")), [])

    def test_no_other_site_shows_it_in_a_frame(self):
        for path in ("/", f"/{self.lib.addresses.visible[0].slug}/"):
            self.assertIn("frame-ancestors 'self'", self.ask(path)[1]["Content-Security-Policy"])


class Sessions(Site):
    def test_signing_in(self):
        self.set_password()
        self.cookie = ""
        self.assertFalse(self.is_open())
        self.assertEqual(self.sign_in(), (200, {}))
        self.assertTrue(self.is_open())
        for part in ("; HttpOnly", "; SameSite=Lax", "; Path=/", f"; Max-Age={login.AGE}"):
            self.assertIn(part, self.set_cookie)
        self.assertNotIn("Secure", self.set_cookie)
        self.lib.address = "https://notes.example.org"
        self.assertIn("; Secure", login.cookie(self.lib)["Set-Cookie"])

    def test_the_same_letters_typed_on_another_system(self):
        self.set_password()
        self.assertEqual(self.sign_in(SECRET.replace("é", "e\u0301"))[0], 200)

    def test_signing_in_leads_nowhere_else(self):
        self.set_password()
        for path in ("//example.org/x", "/%2F/example.org", "/\\example.org", "/search?to=http://example.org"):
            status, headers, body = self.ask(path, cookie="")
            self.assertEqual((status, headers["Location"]), (401, None))
            self.assertNotIn(b"example.org", body)
        for sent in ({"to": "http://example.org"}, {"go": "//example.org"}):
            status, headers, body = self.ask(
                login.SIGN_IN + "?to=//example.org", "POST", {"password": SECRET} | sent, cookie=""
            )
            self.assertEqual((status, headers["Location"], json.loads(body)), (200, None, {}))

    def test_a_tampered_cookie(self):
        self.set_password()
        name, _, value = self.cookie.partition("=")
        until, other, signed = value.split(".")
        self.assertTrue(self.is_open(f"theme=x; {name}={value}; other=1"))
        self.assertTrue(self.is_open(f"{name}=old; {name}={value}"))
        for bad in (
            f"{int(until) + 1}.{other}.{signed}",
            f"{until}.x{other}.{signed}",
            f"{until}.{other}.{signed[:-1]}{'0' if signed[-1] != '0' else '1'}",
            f"{until}.{other}.",
            f"{until}.{signed}",
            f".{signed}",
            until,
            "",
            "é.é",
            f"{until}.{other}.{signed}.x",
        ):
            self.assertFalse(self.is_open(f"{name}={bad}".encode().decode("latin-1")), bad)
        self.assertFalse(self.is_open(f"x{name}={value}"))

    def test_a_session_ends_after_a_year(self):
        self.set_password()
        with mock.patch.object(login.time, "time", return_value=time.time() + login.AGE + 5):
            self.assertFalse(self.is_open())

    def test_the_cookie_of_another_compendium(self):
        other = self.data.parent / "Other"
        config.init(other)
        lib, port = self.serve(other)
        for data in (self.data, other):
            login.write(data, SECRET)
        theirs = login.cookie(lib)["Set-Cookie"].split(";")[0]
        self.assertEqual(self.ask("/settings", cookie=theirs, port=port)[0], 200)
        self.assertFalse(self.is_open(theirs))
        self.assertFalse(self.is_open(f"{login.cookie_name(self.lib)}={theirs.partition('=')[2]}"))
        (self.data / login.FILE).write_bytes((other / login.FILE).read_bytes())  # even with the same key
        self.assertFalse(self.is_open(f"{login.cookie_name(self.lib)}={theirs.partition('=')[2]}"))

    def test_a_change_signs_the_others_out(self):
        self.set_password()
        first = self.cookie
        self.assertEqual(self.sign_in()[0], 200)
        self.assertEqual(
            self.settings(current=SECRET, new="another one", again="another one"), (200, {"go": "/settings"})
        )
        self.assertTrue(self.is_open())
        self.assertFalse(self.is_open(first))
        self.assertEqual(self.sign_in(), (401, {"error": "Wrong password."}))
        self.assertEqual(self.sign_in("another one")[0], 200)

    def test_an_open_stream_ends_with_its_session(self):
        self.set_password()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        self.addCleanup(c.close)
        c.request("GET", ask.PREFIX + "events", headers={"Host": f"localhost:{self.port}", "Cookie": self.cookie})
        r = c.getresponse()
        self.assertTrue(r.readline().startswith(b"id: "))
        r.readline(), r.readline()
        login.write(self.data, "another one")
        chat = self.lib.ask.new()
        chat.add({"ask": "ZEBRA", "agent": "claude", "model": "", "effort": "", "about": []})
        with self.lib.ask.news:
            self.lib.ask.chats[chat.path.stem] = chat
            self.lib.ask.news.notify_all()
        self.assertEqual(r.read(), b"")


class SigningOut(Site):
    def sign_out(self, **headers):
        status, back, body = self.ask(login.SIGN_OUT, "POST", {}, **headers)
        self.taken(back)
        return status, json.loads(body)

    def ended(self):
        return [p.name for p in (self.data / login.ENDED).glob("[0-9]*")]

    def test_it_ends_this_session_alone_and_copies_of_it(self):
        self.set_password()
        other = self.cookie
        self.sign_in()
        copied = self.cookie
        self.assertNotEqual(other, copied)
        self.assertEqual(self.sign_out(), (200, {}))
        self.assertIn("Max-Age=0", self.set_cookie)
        self.assertEqual(self.cookie, login.cookie_name(self.lib) + "=")
        self.assertFalse(self.is_open())
        self.assertFalse(self.is_open(copied))
        self.assertTrue(self.is_open(other))
        self.assertEqual(self.sign_out()[0], 401)
        self.assertEqual(self.sign_in(), (200, {}))
        self.assertTrue(self.is_open())

    def test_sessions_that_are_over_are_not_kept(self):
        self.set_password()
        with mock.patch.object(login.time, "time", return_value=time.time() - login.AGE + 1):
            self.sign_in()
            self.assertEqual(self.sign_out()[0], 200)
        self.assertEqual(len(self.ended()), 1)
        with mock.patch.object(login.time, "time", return_value=time.time() + 5):
            (self.data / login.ENDED / ".DS_Store").touch()
            self.sign_in()
            session = self.cookie.partition("=")[2].rpartition(".")[0]
            self.assertEqual(self.sign_out()[0], 200)
        self.assertEqual(self.ended(), [session])

    def test_a_password_changed_or_removed_meanwhile_stays_so(self):
        self.set_password()
        was = login.sessions
        for change in (lambda: login.write(self.data, "another one"), lambda: login.remove(self.data)):

            def found(*a, change=change):
                sessions = was(*a)
                change()
                return sessions

            handler = mock.Mock(**{"get.return_value": self.cookie})
            with mock.patch.object(login, "sessions", found):
                login.sign_out(self.lib, handler)
            kept = login.read(self.data)
            if kept:
                login.check(kept, "another one")
                self.cookie = login.cookie(self.lib)["Set-Cookie"].split(";")[0]
        self.assertIsNone(kept)

    def test_only_its_own_pages_can(self):
        self.set_password()
        for headers in (
            {"Origin": "http://example.org"},
            {"Origin": f"http://localhost:{self.port + 1}"},
            {"Content_Type": "text/plain"},
        ):
            self.assertEqual(self.sign_out(**headers)[0], 403)
        self.assertNotEqual(self.ask(login.SIGN_OUT)[0], 200)
        self.assertTrue(self.is_open())

    def test_an_open_stream_ends(self):
        self.set_password()
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        self.addCleanup(c.close)
        c.request("GET", ask.PREFIX + "events", headers={"Host": f"localhost:{self.port}", "Cookie": self.cookie})
        r = c.getresponse()
        self.assertTrue(r.readline().startswith(b"id: "))
        r.readline(), r.readline()
        self.assertEqual(self.sign_out()[0], 200)
        chat = self.lib.ask.new()
        chat.add({"ask": "ZEBRA", "agent": "claude", "model": "", "effort": "", "about": []})
        with self.lib.ask.news:
            self.lib.ask.chats[chat.path.stem] = chat
            self.lib.ask.news.notify_all()
        self.assertEqual(r.read(), b"")

    def test_the_menu_has_it_only_with_a_password(self):
        self.assertNotIn('id="sign-out"', self.ask("/settings")[2].decode())
        self.assertEqual(self.sign_out()[0], 200)
        self.assertIsNone(login.read(self.data))
        self.set_password()
        self.assertIn('id="sign-out"', self.ask("/settings")[2].decode())

    def test_also_while_the_config_has_a_problem(self):
        self.set_password()
        (self.data / config.CONFIG).write_text("site: [", encoding="utf-8")
        self.assertEqual(self.sign_out()[0], 200)
        self.assertFalse(self.is_open())


class Tries(Site):
    def test_a_wrong_password_takes_a_while(self):
        self.set_password()
        with mock.patch.object(login, "WAIT", 0.4):
            start = time.monotonic()
            self.assertEqual(self.sign_in("wrong"), (401, {"error": "Wrong password."}))
            self.assertGreaterEqual(time.monotonic() - start, 0.4)

    def test_many_tries_wait_in_a_short_line_and_hold_up_nobody_else(self):
        self.set_password()
        mine, done = self.cookie, []
        with mock.patch.object(login, "WAIT", 0.4):
            start = time.monotonic()
            tries = [
                threading.Thread(
                    target=lambda: done.append(self.ask(login.SIGN_IN, "POST", {"password": "wrong"}, cookie="")[0])
                )
                for _ in range(12)
            ]
            tries += [
                threading.Thread(
                    target=lambda: done.append(
                        self.ask(login.ADDRESS, "POST", {"remove": True, "current": "wrong"}, cookie=mine)[0]
                    )
                )
            ]
            for t in tries:
                t.start()
            time.sleep(0.1)
            asked = time.monotonic()
            self.assertTrue(self.is_open(mine))
            with self.lib.writing:  # free for the edits of others
                pass
            self.assertLess(time.monotonic() - asked, 0.3)
            for t in tries:
                t.join()
            self.assertEqual(len(done), 13)
            self.assertIn(done.count(429), range(1, 13 - login.EACH))
            self.assertGreaterEqual(time.monotonic() - start, 0.4 * done.count(401))  # one at a time
        self.assertEqual(self.sign_in()[0], 200)

    def test_what_is_not_a_password(self):
        self.set_password()
        for sent, expected in (
            ({"password": None}, 401),
            ({"password": ["a"]}, 401),
            ({"password": "a" * 5000}, 401),
            ({"password": "\ud800"}, 401),
            ({}, 400),
            ([], 400),
            (b"{", 400),
            (b"", 400),
        ):
            self.assertEqual(self.ask(login.SIGN_IN, "POST", sent, cookie="")[0], expected, sent)


class Setting(Site):
    def test_without_a_password_nothing_differs(self):
        self.assertTrue(self.is_open(""))
        for path in ("/", "/settings", "/inbox", server.INFO):
            status, headers, _ = self.ask(path, cookie="")
            self.assertEqual((status, headers["Set-Cookie"]), (200, None))
        self.assertIn(b"<b>Password</b><small>Off</small>", self.ask("/settings")[2])
        self.assertIn("Set password", self.ask(login.ADDRESS)[2].decode())
        self.assertFalse((self.data / agents.LOGIN).exists())
        self.assertEqual(self.sign_in("anything"), (200, {}))

    def test_what_is_kept(self):
        self.set_password()
        folder = self.data / ".compendium" / "login"
        self.assertEqual({p.name for p in folder.iterdir()}, {".gitignore", ".ignore", "password.json"})
        self.assertEqual((folder / ".gitignore").read_text(), "*\n")
        kept = (folder / "password.json").read_text()
        self.assertEqual(set(json.loads(kept)), {"salt", "hash", "key"})
        self.assertNotIn("horse", kept)
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE((folder / "password.json").stat().st_mode), 0o600)
        self.assertIn(b"<b>Password</b><small>On</small>", self.ask("/settings")[2])
        page = self.ask(login.ADDRESS)[2].decode()
        self.assertIn("Each browser stays signed in for up to a year.", page)
        self.assertIn("This signs you out of other sessions.", page)

    def test_the_real_cost_of_a_check(self):
        with mock.patch.object(login, "SCRYPT", {"n": 2**15, "r": 8, "p": 3, "maxmem": 64 << 20}):
            self.set_password()
            self.assertEqual(self.sign_in()[0], 200)

    def test_what_is_refused(self):
        for sent, why in (
            (
                {"new": "short", "again": "short"},
                {"error": "The new password needs at least 8 characters.", "at": "new"},
            ),
            ({"new": SECRET, "again": "other"}, {"error": "Passwords don’t match.", "at": "again"}),
            ({}, {"error": "Compendium couldn’t read the request."}),
        ):
            self.assertEqual(self.settings(**sent), (422, why))
        self.assertIsNone(login.read(self.data))
        self.set_password()
        for sent in (
            {"new": "another one", "again": "another one"},
            {"new": "another one", "again": "another one", "current": "wrong"},
            {"remove": True},
            {"remove": True, "current": "wrong"},
        ):
            self.assertEqual(self.settings(**sent), (422, {"error": "Wrong password.", "at": "current"}))
        self.assertEqual(self.sign_in()[0], 200)

    def test_removing(self):
        self.set_password()
        self.assertEqual(self.settings(remove=True, current=SECRET), (200, {}))
        self.assertIn("Max-Age=0", self.set_cookie)
        self.assertFalse((self.data / login.FILE).exists())
        self.assertTrue(self.is_open(""))

    def test_a_broken_file_keeps_the_site_closed(self):
        self.set_password()
        for text in ("", "{}", "[]", '{"salt": "", "hash": "", "key": ""}', '{"salt": 1, "hash": 2, "key": 3}'):
            (self.data / login.FILE).write_text(text)
            self.assertFalse(self.is_open(), text)
            self.assertEqual(self.sign_in("")[0], 401, text)
        self.assertTrue(login.remove(self.data))
        self.assertTrue(self.is_open(""))

    def test_the_command_while_the_server_runs(self):
        self.set_password()
        self.assertFalse(self.is_open(""))

        def run(*args, cwd=self.data / TERM):
            r = subprocess.run(
                [sys.executable, "-c", "from compendium.cli import main; main()", *args],
                cwd=cwd,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            return r.returncode, r.stdout + r.stderr

        self.assertNotEqual(run("password")[0], 0)
        self.assertFalse(self.is_open(""))
        self.assertEqual(
            run("password", "--remove"), (0, "The password is removed. The site opens without asking for one.\n")
        )
        self.assertTrue(self.is_open(""))
        self.assertEqual(run("password", "--remove"), (0, "This compendium has no password.\n"))
        self.assertIn("compendium password --remove", run("password", "--help")[1])
        self.assertNotEqual(run("password", "--remove", cwd=self.data.parent)[0], 0)


class Agents(unittest.TestCase):
    FAKE = r"""
import json, os, sys
if "login" in sys.argv: sys.exit()
def read(): return json.loads(input())
def reply(m, **r): print(json.dumps(dict(id=m["id"], result=r)), flush=True)
reply(read()); read(); m = read(); p = m["params"]
open("sent", "w").write(json.dumps(p))
reply(m, thread=dict(id="s"), **(dict(activePermissionProfile=dict(id=p["permissions"])) if "permissions" in p and not os.path.exists("old") else {}))
reply(read(), turn=dict(id="t"))
print(json.dumps(dict(method="turn/completed", params=dict(threadId="s", turn=dict(status="completed")))), flush=True)
"""

    def test_none_may_remove_or_read_it(self):
        args = agents.claude_args("", None)
        denied = args[args.index("--disallowedTools") :]
        for rule in ("Bash(compendium password*)", "Read(./.compendium/login/**)", "Edit(./.compendium/login/**)"):
            self.assertIn(rule, denied)
        self.assertNotIn("Bash(compendium password *)", args[: args.index("--disallowedTools")])
        rules = json.loads(agents.opencode_env()["OPENCODE_CONFIG_CONTENT"])["permissions"]

        def effect(action, on):  # the last rule that fits counts
            def fits(r):
                return r["action"] in ("*", action) and re.fullmatch(re.escape(r["resource"]).replace(r"\*", ".*"), on)

            return [r["effect"] for r in rules if fits(r)][-1]

        for action, on in (
            ("read", ".compendium/login/password.json"),
            ("edit", ".compendium/login/password.json"),
            ("shell", "cat .compendium/login/password.json"),
            ("shell", "cat .compendium//login/password.json"),
            ("shell", "compendium password --remove"),
            ("read", ".compendium/conversations/a.jsonl"),
        ):
            self.assertEqual(effect(action, on), "deny", on)
        self.assertEqual((effect("read", "Notes.md"), effect("shell", "cat Notes.md")), ("allow", "allow"))
        for command in (
            "compendium password --remove",
            "compendium document .compendium/login/password.json",
            "compendium context .compendium\\login",
            "compendium document .compendium//login/x",
            "compendium document .compendium/./login/x",
            "compendium document '.compendium'/login/x",
            "compendium document .Compendium/Login/x",
        ):
            self.assertFalse(agents.allowed_command(command, Path.cwd()), command)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            (folder / ".compendium/login").mkdir(parents=True)
            self.assertTrue(agents.allowed_command("compendium document Notes.md", folder))
            for command, cwd in (
                ("compendium document password.json", ".compendium/login"),
                ("compendium document login/password.json", str(folder / ".compendium")),
                ("compendium document Notes.md", str(folder.parent)),
            ):
                self.assertFalse(agents.allowed_command(command, folder, cwd=cwd), command)
            ran = subprocess.run(
                [sys.executable, "-c", "from compendium.cli import main; main()", "document", "login/password.json"],
                cwd=folder / ".compendium",
                capture_output=True,
                text=True,
            )
            self.assertIn("is private", ran.stderr)
        self.assertIn(".compendium/login", ask.INSTRUCTIONS)

    def test_the_student_is_not_asked_to_allow_it(self):
        turn = agents.Turn("antigravity", Path.cwd(), "", None, "", self.fail, attended=True)
        self.assertEqual(turn.allow("run a command", "cat .compendium/login/password.json"), "no")

    @unittest.skipIf(os.name == "nt", "its sandbox there does not hold such a rule")
    def test_the_sandbox_of_codex_leaves_it_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            data, events = Path(tmp).resolve(), []
            (data / "agent.py").write_text(self.FAKE)

            def turn():
                events.clear()
                with mock.patch.object(agents, "program", lambda agent: [sys.executable, str(data / "agent.py")]):
                    agents.Turn("codex", data, "hello", None, "", events.append).run()
                return json.loads((data / "sent").read_text())

            sent = turn()
            self.assertEqual(
                (sent["sandbox"], "permissions" in sent, events[-1]), ("workspace-write", False, {"end": "done"})
            )
            config.init(data)
            login.write(data, SECRET)
            sent = turn()
            self.assertEqual(
                (sent["permissions"], "sandbox" in sent, events[-1]), ("compendium", False, {"end": "done"})
            )
            self.assertEqual(
                sent["config"]["permissions"]["compendium"],
                {"extends": ":workspace", "filesystem": {":workspace_roots": {".compendium/login": "deny"}}},
            )
            (data / "old").touch()  # one that does not know such rules
            turn()
            self.assertEqual(events[-1], {"error": "Update Codex: run `codex update`."})


if __name__ == "__main__":
    unittest.main()
