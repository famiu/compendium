"""One question to the student's own agent. Only the agent talks to its provider."""

import base64
import contextlib
import datetime as dt
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from compendium import SKILL, dates, programs, version
from compendium.cli import COMMANDS

# Name, program, how to sign in.
AGENTS = {
    "claude": ("Claude Code", "claude", "claude auth login"),
    "codex": ("Codex", "codex", "codex login"),
    "opencode": ("OpenCode", "opencode", "opencode auth login"),
    "antigravity": ("Antigravity", "agy", "agy login"),
}
EFFORTS = ("low", "medium", "high", "xhigh", "max")  # those that suit one question
ACPS = ("opencode", "antigravity")  # the agents that use the Agent Client Protocol
READ_AGENTS_MD = ("codex", "opencode")  # the agents that load the AGENTS.md of the folder they work in
OFF_LIMITS = ("setup", "upgrade", "uninstall", "serve", "password")  # commands no agent the site starts may run
LOGIN = ".compendium/login"  # holds the password of the site (library/login.py), which no agent may read or change
LOOKS = ("ls", "pwd", "cat", "git status", "git diff", "git log")  # what OpenCode runs without asking
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class Failed(Exception):
    """Why the agent could not answer, for the student. resets is when the limit in the way does."""

    resets = 0


class Gone(Failed):
    """The agent no longer has the session."""


# The ids the agents give their sessions. What deletes one goes by its id, in a path or a command.
SESSION = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}|ses_[0-9A-Za-z]{10,60}")
NOT_FOUND = re.compile(r"session not found|no rollout found", re.I)  # what ACP agents and Codex say of one that is gone


def program(agent: str) -> list[str]:
    name, exe, _ = AGENTS[agent]
    path = programs.find(exe)
    if not path:
        raise FileNotFoundError(f"Install {name} to use it here.")
    return [path]


def sign_in(agent: str) -> str:
    return f"Sign in to {AGENTS[agent][0]}: run `{AGENTS[agent][2]}`."


def statuses() -> list[dict]:
    """The status of every agent."""
    with ThreadPoolExecutor(len(AGENTS)) as threads:
        return list(threads.map(status, AGENTS))


def status(agent: str) -> dict:
    """Check the program locally. OpenCode needs no sign-in: it has free models, and providers may be set in its own settings."""
    name, exe, _ = AGENTS[agent]
    result = {"id": agent, "name": name, "installed": True, "usable": False}

    def ran(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            program(agent) + list(args),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT if agent == "antigravity" else subprocess.DEVNULL,
            timeout=8,
            creationflags=NO_WINDOW,
        )

    args = {
        "claude": ["auth", "status", "--json"],
        "codex": ["login", "status"],
        "opencode": ["acp", "--help"],
        "antigravity": ["--help"],
    }
    try:
        check = ran(*args[agent])
        reason = ""
        if agent == "antigravity" and (check.returncode or not re.search(rb"(?m)^\s*acp\s", check.stdout)):
            reason = "Update Antigravity: run `agy update`."
        elif agent == "opencode" and check.returncode:
            reason = "Update OpenCode: run `opencode upgrade`."
        elif agent == "antigravity":
            reason = sign_in(agent) if ran("login", "--status").returncode else ""
        elif check.returncode or (agent == "claude" and not json.loads(check.stdout)["loggedIn"]):
            reason = sign_in(agent)
    except FileNotFoundError:
        result["installed"] = False
        reason = f"Install {name} to use it here."
    except (OSError, subprocess.TimeoutExpired, ValueError, KeyError, TypeError):
        reason = f"Could not check {name}. Try running `{exe}`."
    return result | {"usable": not reason, "reason": reason}


def valid(agent, model, effort) -> bool:
    """Whether a page may have sent this choice of an agent, its model and its effort, the last two "" to leave them to it."""
    return (
        agent in AGENTS
        and isinstance(model, str)
        and (not model or bool(re.fullmatch(r"\w[\w./:@+\[\] -]{0,199}", model)))
        and (not effort or effort in EFFORTS)
    )


def commands() -> set[str]:
    return (COMMANDS.keys() - set(OFF_LIMITS)) | {"--help", "--version", "-h"}


def names_login(text: str) -> bool:
    """Whether what an agent wants names the folder of the password, however it is written."""
    return LOGIN in re.sub(r"/(\./|/)+", "/", re.sub(r"""["']""", "", text).replace("\\", "/")).casefold()


def in_login(path: Path) -> bool:
    """Whether a file is in the folder of the password once symlinks are followed."""
    return f"/{LOGIN}/" in f"{path.resolve().as_posix()}/".casefold()


def allowed_command(command: str, folder: Path, wrapped: bool = False, cwd: str | None = None) -> bool:
    """Whether a command, run in cwd or else in the folder, needs no approval: one compendium command, with no shell substitutions or paths outside the folder."""
    try:
        words = shlex.split(command)
        if (
            wrapped
            and len(words) == 3
            and re.fullmatch(r"(/usr)?/bin/(ba|z)?sh", words[0])
            and words[1] in ("-c", "-lc")
        ):
            command = words[2]
            words = shlex.split(command)
        # Within quotes a character is itself, but for those a shell expands in double ones.
        bare = re.sub(r"""'[^']*'|"[^"`$%!\\]*\"""", "", command)
        if (
            len(words) < 2
            or words[0] != "compendium"
            or words[1] not in commands()
            or re.search(r"""[;&|<>`$(){}*?~%!\\'"]""", bare)
            or re.search(r"[\r\n]", command)
        ):
            return False
        named = [folder / (cwd or "") / word.split("=", 1)[-1] for word in words[2:]]
        return not names_login(command) and all(
            path.resolve().is_relative_to(folder) and not in_login(path) for path in named
        )
    except (OSError, ValueError):
        return False


def opencode_env(tools: bool = True, web: bool = False, reads: tuple[Path, ...] = ()) -> dict:
    """OpenCode has no mode that decides what to ask about, and by default asks about nothing. Of the rules, the last that fits counts."""
    config = json.loads(os.environ.get("OPENCODE_CONFIG_CONTENT") or "{}")
    if not tools:
        # OpenCode answers a request without any tools from its free models with "Free usage limit reached".
        # So it is given one, reading, and ACP.request refuses each use of it.
        config["permissions"] = config.get("permissions", []) + [
            {"action": a, "resource": "*", "effect": e} for a, e in (("*", "deny"), ("read", "ask"))
        ]
        return os.environ | {"OPENCODE_CONFIG_CONTENT": json.dumps(config)}
    rules = [
        ("*", "*", "ask"),
        *((action, "*", "allow") for action in ("read", "edit", "glob", "grep")),
        *((action, "*", "allow") for action in ("webfetch", "websearch") if web),
        *(
            (action, f"{folder.as_posix()}/*", effect)
            for folder in (SKILL, *reads)
            for action, effect in (("external_directory", "allow"), ("edit", "deny"))
        ),
        *(
            (action, f"{folder}/*", "deny")
            for folder in (".compendium/conversations", LOGIN)
            for action in ("read", "edit")
        ),
        *(("shell", command + end, "allow") for command in LOOKS for end in ("", " *")),
        *(("shell", f"compendium {name} *", "allow") for name in sorted(commands())),
        ("question", "*", "allow"),
        ("shell", "*>*", "ask"),
        ("shell", "* --output*", "ask"),
        *(("shell", f"compendium {name}*", "deny") for name in OFF_LIMITS),
        ("shell", "*.compendium*login*", "deny"),
    ]
    config["permissions"] = config.get("permissions", []) + [
        {"action": a, "resource": on, "effect": e} for a, on, e in rules
    ]
    return os.environ | {"OPENCODE_CONFIG_CONTENT": json.dumps(config)}


def skill() -> str:
    """The skill as part of the instructions, so that the agent has no need to open it."""
    text = (SKILL / "SKILL.md").read_text(encoding="utf-8").split("\n---\n", 1)[1]
    return f"\n\nThis is the compendium skill, loaded already: do not load it or open its SKILL.md. <skill> is {SKILL.as_posix()}\n{text}"


def claude_args(
    instructions: str,
    session: str | None,
    model: str = "",
    effort: str = "",
    subagents: bool = False,
    questions: bool = False,
    web: bool = False,
    reads: tuple[Path, ...] = (),
) -> list[str]:
    # fmt: off
    args = [  # each option on a line with its value
        "-p",
        "--input-format", "stream-json",
        "--output-format", "stream-json",
        "--include-partial-messages",
        "--verbose",
        "--append-system-prompt", instructions,
        "--strict-mcp-config",
        "--permission-mode", "auto",
        "--permission-prompt-tool", "stdio",
        "--tools", "Read,Glob,Grep,Edit,Write,Bash,Skill"
        + ",Agent" * subagents + ",AskUserQuestion" * questions + ",WebFetch,WebSearch" * web,
        "--allowedTools",
        *["Agent"] * subagents,
        "Read(./**)", "Glob(./**)", "Grep(./**)", "Edit(./**)", "Write(./**)",
        "Read(~/.claude/skills/compendium/**)", f"Read(/{SKILL.as_posix()}/**)", "Skill(compendium)",
        *["WebFetch", "WebSearch"] * web,
        *(f"{tool}(/{folder.as_posix()}/**)" for folder in reads for tool in ("Read", "Glob", "Grep")),
        *(f"Bash(compendium {name} *)" for name in sorted(commands())),
        "--disallowedTools",
        *(f"Bash(compendium {name}*)" for name in OFF_LIMITS),
        "Read(./.compendium/conversations/**)", "Edit(./.compendium/conversations/**)",
        f"Read(./{LOGIN}/**)", f"Edit(./{LOGIN}/**)",
        *(f"Edit(/{folder.as_posix()}/**)" for folder in reads),
    ]
    # fmt: on
    return (
        args
        + (["--resume", session] if session else [])
        + (["--model", model] if model else [])
        + (["--effort", effort] if effort else [])
    )


def claude_reply_args(instructions: str, schema: dict, model: str, effort: str) -> list[str]:
    """For a reply in the form of schema, with no tools."""
    # fmt: off
    return [  # each option on a line with its value
        "-p",
        "--input-format", "stream-json",
        "--output-format", "stream-json",
        "--verbose",
        "--system-prompt", instructions,
        "--strict-mcp-config",
        "--tools", "",
        "--no-session-persistence",
        "--json-schema", json.dumps(schema),
    ] + (["--model", model] if model else []) + (["--effort", effort] if effort else [])
    # fmt: on


def offer(key: str, name: str, about: str = "", group: str = "", efforts=(), effort: str | None = "") -> dict:
    efforts = [e for e in EFFORTS if e in efforts]
    return {
        "id": key,
        "name": name,
        "about": about,
        "group": group,
        "efforts": efforts,
        "effort": effort if effort in efforts else "",
    }


def models(agent: str, folder: Path) -> dict:
    """The models the agent offers with the student's account, and the one it uses unless told
    otherwise, as the program itself lists them, each with the efforts it can be asked for and
    the one it has unless told otherwise. Nothing is asked of a model."""
    sessions = []
    turn = Turn(agent, folder, "", None, "", lambda event: sessions.append(event["session"]))
    late = threading.Timer(20, turn.stop)
    late.start()
    try:
        found, current = turn.start(turn.list_models)
    except (Failed, OSError, ValueError, TypeError, KeyError, AttributeError, IndexError):
        found, current = [], ""
    finally:
        late.cancel()
    for session in sessions:
        forget(agent, session, folder)
    if current and current not in [m["id"] for m in found]:
        found.insert(0, offer(current, current))
    return {"models": found, "current": current}


def forget(agent: str, session: str, folder: Path) -> bool:
    """Delete a session that Compendium started and that is not running. Whether the agent has no copy of it left."""
    if not SESSION.fullmatch(session):
        return False
    turn = Turn(agent, folder, "", session, "", lambda event: None)
    late = threading.Timer(20, turn.stop)
    late.start()
    try:
        if agent == "claude":
            forget_claude(session)
        elif agent == "antigravity":
            forget_antigravity(session, folder)
        else:
            turn.start((Codex if agent == "codex" else ACP)(turn).forget)
    except Gone:
        pass
    except (Failed, OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError, AttributeError):
        return False
    finally:
        late.cancel()
    return not turn.stopped


def forget_claude(session: str) -> None:
    """Claude Code has no command for this, so do as Anthropic's Agent SDK does. Of a session that it has removed by
    itself there is nothing to find."""
    home = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    for file in home.glob(f"projects/*/{session}.jsonl"):
        file.unlink(missing_ok=True)
    for kept in home.glob(f"projects/*/{session}"):
        shutil.rmtree(kept)


def forget_antigravity(session: str, folder: Path) -> None:
    """Its ACP cannot delete a session, and its own command can. Without an id, that would match others."""
    done = subprocess.run(
        [*program("antigravity"), "conversations", "clean", "--yes", session],
        cwd=folder,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=20,
        creationflags=NO_WINDOW,
    )
    if done.returncode and b"not found" not in done.stdout:
        raise Failed


def kill_tree(pid: int) -> None:
    """The program may itself be a launcher."""
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(pid)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=NO_WINDOW,
        )
    else:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(pid, signal.SIGKILL)


def watch(pid: int) -> None:
    """A pipe held only by the Library closes if it dies in the middle of a turn."""
    if not sys.stdin.buffer.read(1):
        kill_tree(pid)


class Turn:
    """One child process, including when continuing a session. stop may come from another thread."""

    def __init__(
        self,
        agent: str,
        folder: Path,
        text: str,
        session: str | None,
        instructions: str,
        on,
        model: str = "",
        effort: str = "",
        subagents: bool = False,
        unnamed: str = "",
        attended: bool = False,
        questions: bool = False,
        schema: dict | None = None,
        pictures: tuple[Path, ...] = (),
        web: bool = False,
        reads: tuple[Path, ...] = (),
        anew: Callable[[], str] | None = None,
    ):
        self.agent, self.folder, self.text = agent, folder, text
        self.session, self.instructions, self.on, self.model, self.effort = session, instructions, on, model, effort
        self.subagents = subagents  # whether it may start some, which only Claude Code can here
        self.unnamed = unnamed  # the question that began the conversation, while it has no title
        self.attended = attended  # whether the student is there to allow what the agent asks for
        self.questions = questions  # whether it may put questions to the student
        self.schema, self.pictures = (
            schema,
            pictures,
        )  # for reply(): the form of the answer, and the photos sent with the question
        self.web = web  # whether it may open web pages
        self.reads = reads  # the folders outside its own that it may read without asking
        self.anew = anew  # gives the text that starts a new session when the agent no longer has this one
        self.asked = None  # what it asks for or about now, until answered
        self.answer_given = None
        self.answered = threading.Condition()
        self.process: subprocess.Popen[str] | None = None
        self.stopped = False
        self.steps = {}
        self.edits = {}  # the files each use of a tool that writes is given
        self.edited = set()  # the files it reports having written; a shell command writes without a report
        self.said = False
        self.full = 0  # when a limit that is used up resets

    def stop(self) -> None:
        self.stopped = True
        if self.process and self.process.poll() is None:
            kill_tree(self.process.pid)
        with self.answered:
            self.answered.notify_all()

    def allow(self, wants: str, what: str, always: str | None = None) -> str:
        """Ask the student whether the agent may do something, and wait: once, always or no. always is
        what it could go on doing without asking, or None when the agent has no such choice."""
        if not self.attended or names_login(what):
            return "no"
        return self.wait(
            {"allow": uuid.uuid4().hex, "wants": f"{AGENTS[self.agent][0]} wants to {wants}", "what": what}
            | ({} if always is None else {"always": always})
        )

    def pose(self, questions: list[dict]) -> list[dict]:
        """Put questions to the student, and wait for the answer to each: picked, the numbers of the
        choices, and typed, what they wrote. Both are empty for one left to the agent."""
        return self.wait(posed(questions))

    def wait(self, asked: dict):
        self.asked = asked
        self.on(asked)
        with self.answered:
            self.answered.wait_for(lambda: self.asked is not asked or self.stopped)
            if self.stopped:
                raise Failed
            return self.answer_given

    def reply(self, kind: str, key: str, answer, event: dict) -> bool:
        """The student's answer to what it asks, "allow" or "asked", from another thread, and the event
        that records it. False when it no longer waits for one."""
        with self.answered:
            if not self.asked or self.asked.get(kind) != key or (answer == "always" and "always" not in self.asked):
                return False
            self.asked, self.answer_given = None, answer
            self.on(event)
            self.answered.notify_all()
            return True

    def run(self) -> None:
        """Report session, title, text, step and limit events, then one end or error."""
        name = AGENTS[self.agent][0]
        event = {"end": "done"}
        try:
            reason = status(self.agent)["reason"]
            if reason == sign_in(self.agent):  # it can say so wrongly for a moment, as another of its runs ends
                time.sleep(1)
                reason = status(self.agent)["reason"]
            if reason:
                raise Failed(reason)
            if not self.stopped:
                try:
                    self.start(self.answer)
                except Gone:
                    if not self.anew:
                        raise
                    self.session, self.text = None, self.anew()
                    if not self.stopped:
                        self.start(self.answer)
        except Failed as e:
            event = {"error": str(e)} | ({"resetsAt": e.resets} if e.resets else {})
        except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError):
            event = {"error": f"{name} ended unexpectedly. Try asking again."}
        self.on({"end": "stopped"} if self.stopped else event)

    def answer(self) -> None:
        self.claude() if self.agent == "claude" else (Codex if self.agent == "codex" else ACP)(self).answer()

    def list_models(self) -> tuple[list[dict], str]:
        return (
            self.claude_models() if self.agent == "claude" else (Codex if self.agent == "codex" else ACP)(self).models()
        )

    def start(self, talk):
        """Start the program and give what talk does with it."""
        command = program(self.agent)  # before env, since finding it may add its folder to PATH
        env = opencode_env(not self.schema, self.web, self.reads) if self.agent == "opencode" else None
        if self.agent == "claude" and self.schema:
            args = claude_reply_args(self.instructions, self.schema, self.model, self.effort)
        elif self.agent == "claude":
            args = claude_args(
                self.instructions + skill(),
                self.session,
                self.model,
                self.effort,
                self.subagents,
                self.questions,
                self.web,
                self.reads,
            )
            # The reply would end before subagents in the background have.
            env = os.environ | {"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"}
        elif self.agent == "codex":
            args = ["app-server"]
        else:
            args = ["acp"]
        with subprocess.Popen(
            command + args,
            cwd=self.folder,
            env=env,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            encoding="utf-8",
            start_new_session=os.name != "nt",
            creationflags=NO_WINDOW,
        ) as p:
            assert p.stdin  # a pipe
            self.process = p
            try:
                with subprocess.Popen(
                    [sys.executable, "-I", "-c", f"from compendium.agents import watch; watch({p.pid})"],
                    stdin=subprocess.PIPE,
                    creationflags=NO_WINDOW,
                ) as guard:
                    assert guard.stdin  # a pipe
                    try:
                        return None if self.stopped else talk()
                    finally:
                        guard.stdin.write(b".")
            finally:
                with contextlib.suppress(OSError):  # it may have ended without reading all it was sent
                    p.stdin.close()
                try:
                    p.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    kill_tree(p.pid)

    def send(self, message: dict) -> None:
        assert self.process  # only what start() runs sends and reads
        with contextlib.suppress(OSError):  # it has ended, and read() finds out why
            print(json.dumps(message), file=self.process.stdin, flush=True)

    def read(self) -> dict:
        assert self.process and self.process.stdout
        for line in self.process.stdout:
            if line.lstrip().startswith("{"):
                return json.loads(line)
        raise Failed(f"{AGENTS[self.agent][0]} ended unexpectedly. Try asking again.")

    def say(self, text: str | None, new: bool = False) -> None:
        if text:
            self.on({"text": ("\n\n" if self.said and new else "") + text})
            self.said = True

    def name(self, title) -> None:
        """Take the agent's title for a conversation that has none."""
        if self.unnamed and isinstance(title, str) and title.strip():
            self.on({"named": " ".join(title.split())[:80]})

    def limit(self, used: int, minutes: int | None, resets: int | None) -> None:
        self.full = max(self.full, resets or 0) if used >= 100 else self.full
        self.on({"limit": {"used": used, "minutes": minutes, "resetsAt": resets}})

    def step(self, key: str, state: str, title: str = "") -> None:
        previous = self.steps.get(key, {})
        step = {"step": key, "title": (title or previous.get("title", "Working"))[:100], "state": state}
        if step != previous:
            self.steps[key] = step
            self.on(step)

    def wrote(self, key: str) -> None:
        """Count the files of a use of a tool as written, now that it is done."""
        self.edited.update((self.folder / path).resolve() for path in self.edits.pop(key, ()) if path)

    def gone(self) -> Gone:
        return Gone(f"{AGENTS[self.agent][0]} no longer has this conversation. Start a new one.")

    def failed(self, message: str) -> None:
        """Do not put program diagnostics, which may contain private settings, on the page."""
        if self.agent == "opencode" and re.search(
            r"free usage", message, re.I
        ):  # it says so of its free models, whatever the student's plan
            raise Failed("OpenCode says the free usage limit is reached. Choose another model or try again later.")
        if re.search(r"auth|log.?in|sign.?in|401|api.?key|credentials", message, re.I):
            raise Failed(sign_in(self.agent))
        if self.full or re.search(r"\blimit\b|rate.?limit|quota|429", message, re.I):
            at = dt.datetime.fromtimestamp(self.full)
            when = ("" if self.full - time.time() < 86400 else f"on {at:%A} ") + f"at {dates.time(at.time())}"
            reason = Failed(
                f"{AGENTS[self.agent][0]} has reached your plan's usage limit. "
                + (f"It resets {when}." if self.full else "Try again later.")
            )
            reason.resets = self.full
            raise reason
        raise Failed(f"{AGENTS[self.agent][0]} could not answer. Try running `{AGENTS[self.agent][1]}`.")

    def claude_models(self) -> tuple[list[dict], str]:
        def control(subtype: str) -> dict:
            self.send({"type": "control_request", "request_id": subtype, "request": {"subtype": subtype}})
            while (m := self.read()).get("type") != "control_response":
                pass
            return m["response"].get("response") or {}

        found = control("initialize")["models"]
        default = next((m["resolvedModel"] for m in found if m["value"] == "default"), "")
        applied = control("get_settings").get("applied") or {}
        current = applied.get("model") or default
        found = [m for m in found if m["value"] != "default"]
        return (
            [
                offer(
                    m["value"],
                    m["displayName"],
                    m.get("description", ""),
                    "More" if m.get("overflow") else "",
                    m.get("supportedEffortLevels") or (),
                    applied.get("effort"),
                )
                for m in found
            ],
            next((m["value"] for m in found if current in (m["value"], m.get("resolvedModel"))), current),
        )

    def claude(self) -> None:
        self.send(
            {
                "type": "user",
                "message": {
                    "role": "user",
                    "content": [
                        {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": encoded(p)}}
                        for p in self.pictures
                    ]
                    + [{"type": "text", "text": self.text}]
                    if self.pictures
                    else self.text,
                },
            }
        )
        if self.unnamed:
            self.send(
                {
                    "type": "control_request",
                    "request_id": "title",
                    "request": {"subtype": "generate_session_title", "description": self.unnamed, "persist": False},
                }
            )
        new = False
        while True:
            m = self.read()
            kind = m.get("type")
            if kind in ("assistant", "user"):  # a subagent's too
                self.claude_edits(m["message"]["content"])
            if m.get("parent_tool_use_id") and kind != "control_request":
                continue
            if kind == "system" and m.get("subtype") == "init":
                self.on({"session": m["session_id"]})
            elif kind == "control_request" and m["request"]["subtype"] == "can_use_tool":
                self.send(
                    {
                        "type": "control_response",
                        "response": {
                            "subtype": "success",
                            "request_id": m["request_id"],
                            "response": self.permit(m["request"]),
                        },
                    }
                )
            elif kind == "control_response":
                self.name((m["response"].get("response") or {}).get("title"))
            elif kind == "stream_event":
                e = m["event"]
                if e["type"] == "content_block_start":
                    new = True
                elif e["type"] == "content_block_delta" and e["delta"]["type"] == "text_delta":
                    self.say(e["delta"]["text"], new)
                    new = False
            elif kind in ("assistant", "user"):
                for b in m["message"]["content"]:
                    if not isinstance(b, dict):
                        continue
                    if b["type"] == "tool_use":
                        self.step(b["id"], "running", title(b["name"].lower(), b["input"]))
                    elif b["type"] == "tool_result":
                        self.step(b["tool_use_id"], "failed" if b.get("is_error") else "done")
            elif kind == "rate_limit_event":
                info = m["rate_limit_info"]
                for key, w in (info.get("unifiedWindows") or {info.get("rateLimitType"): info}).items():
                    if w and w.get("utilization") is not None:
                        self.limit(
                            round(w["utilization"] * 100),
                            {"five_hour": 300, "seven_day": 10080}.get(key),
                            w.get("resetsAt"),
                        )
            elif kind == "result":
                if m.get("startup_failure_reason") == "resume_target_not_found":
                    raise self.gone()
                if m.get("is_error") or m.get("subtype") != "success":
                    self.failed(m.get("result") or m["subtype"])
                if self.schema:
                    self.said = False
                    self.on({"reply": m.get("structured_output")})
                elif not self.said:
                    self.say(m.get("result"))
                return

    def claude_edits(self, content) -> None:
        for b in content:
            if not isinstance(b, dict):
                continue
            if b["type"] == "tool_use" and b["name"] in ("Edit", "Write"):
                self.edits[b["id"]] = [path_of(b["input"])]
            elif b["type"] == "tool_result" and not b.get("is_error"):
                self.wrote(b["tool_use_id"])

    def permit(self, p: dict) -> dict:
        name, args, offers = p["tool_name"].lower(), p["input"], p.get("permission_suggestions") or []
        if name == "askuserquestion":
            asked = args["questions"]
            given = self.pose(
                [
                    {
                        "question": q["question"],
                        "options": [{"label": o["label"], "about": o.get("description") or ""} for o in q["options"]],
                        "several": bool(q.get("multiSelect")),
                    }
                    for q in asked
                ]
            )
            return {
                "behavior": "allow",
                "updatedInput": args
                | {"answers": {q["question"]: in_words(q, a) or SKIPPED for q, a in zip(asked, given, strict=True)}},
            }
        # Only rules it saves for the compendium folder last longer than the conversation.
        lasting = offers and all(o["type"] == "addRules" and o["destination"] == "localSettings" for o in offers)
        rules = [r.get("ruleContent") or r["toolName"] for o in offers for r in o["rules"]] if lasting else []
        answer = self.allow(
            *wanted(name, args, self.folder), ", ".join(r.removesuffix(" *") for r in rules) if lasting else None
        )
        if answer == "no":
            return {"behavior": "deny", "message": REFUSED}
        return {"behavior": "allow", "updatedInput": args} | (
            {"updatedPermissions": offers} if answer == "always" else {}
        )


def encoded(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode()


def reply(turn: Turn) -> Any:
    """What the agent replies to a turn with a schema, or None when that is not JSON. It may use no tools, so it
    only knows what the question holds. It may write before and after it tries one, and the last JSON counts.
    Raises Failed when it does not get to answer, and gives None when stopped. No session of it is kept."""
    said, found, ended, sessions = [], [], {}, []

    def on(event: dict) -> None:
        if "text" in event:
            said.append(event["text"])
        elif "reply" in event:
            found.append(event["reply"])
        elif "session" in event:
            sessions.append(event["session"])
        elif "end" in event or "error" in event:
            ended.update(event)

    turn.on = on
    turn.run()
    if turn.agent in ACPS:  # the others are told to keep none
        for session in sessions:
            forget(turn.agent, session, turn.folder)
    if "error" in ended:
        raise Failed(ended["error"])
    if turn.stopped or (found and found[0] is not None):
        return found[0] if found else None
    text, last, at = "".join(said), None, 0
    while start := re.compile(r'\{\s*["}]|\[[^\]{]*\{').search(text, at):
        try:
            last, at = json.JSONDecoder().raw_decode(text, start.start())
        except ValueError:  # what is whole inside it is only a part of the reply
            return None
    return last


SKIPPED = "The student left this to you."


def posed(questions: list[dict]) -> dict:
    """The event that puts questions to the student, each with its options and whether several may be picked."""
    return {"asked": uuid.uuid4().hex, "questions": questions}


def in_words(question: dict, answer: dict) -> str:
    """What the student answered, or "" when it is left to the agent."""
    return ", ".join(
        [question["options"][i]["label"] for i in answer["picked"]] + [answer["typed"]] * bool(answer["typed"])
    )


# Agents name what a tool is given in their own ways.
def path_of(args: dict) -> str:
    return args.get("file_path") or args.get("filePath") or args.get("path") or args.get("Path") or ""


def command_of(args: dict) -> str:
    return args.get("command") or args.get("CommandLine") or ""


def title(kind: str | None, args: dict, path: str | None = "") -> str:
    """A step in words a student follows: names of files, and a command without its options."""
    file = Path(path or path_of(args))
    if kind in ("read", "edit", "write", "delete", "move"):
        return kind.capitalize() + " " + ((file.stem if file.suffix == ".md" else file.name) or "a file")
    if kind in ("glob", "grep", "search"):
        pattern = args.get("pattern") or args.get("query") or args.get("search") or ""
        name = pattern.rsplit("/", 1)[-1] if kind == "glob" else pattern
        return f"Look for {name}" if name and not re.search(r"[|*?\\\[\]()+^${}]", name) else "Search the files"
    if kind in ("bash", "execute"):
        words = re.match(r"compendium( [a-z][a-z-]*){1,2}(?= |$)", command_of(args))
        return "Run " + words[0] if words else args.get("description") or args.get("toolSummary") or "Run a command"
    if kind == "agent":
        return args.get("description") or ""
    if kind == "skill":
        return "Read the Compendium skill"
    if kind in ("askuserquestion", "question", "ask_question"):
        return "Ask you a question"
    return ""


def wanted(kind: str, args: dict, folder: Path, path: str = "", name: str = "") -> tuple[str, str]:
    """What the agent wants to do, for the student to allow, and to what."""
    if command := command_of(args):
        return "run a command", command
    path = path or path_of(args)
    if path and kind in ("read", "glob", "grep", "search", "edit", "write", "delete", "move", "other"):
        full = (folder / Path(path).expanduser()).resolve()
        verb = {"edit": "change", "write": "change", "delete": "delete", "move": "move"}.get(kind, "read")
        if full.is_relative_to(folder):
            return f"{verb} a file", full.relative_to(folder).as_posix()
        home = Path.home()
        return f"{verb} files outside your compendium", f"~/{full.relative_to(home).as_posix()}" if full.is_relative_to(
            home
        ) else str(full)
    return f"use {name or kind}", json.dumps(args, ensure_ascii=False) if args else ""


class RPC:
    """One request outstanding at a time. The agent can ask in turn before it replies."""

    def __init__(self, turn: Turn):
        self.turn = turn
        self.info = {"name": "compendium", "version": version()}
        self.number = 0
        self.live = False

    def send(self, **fields) -> None:
        if self.turn.agent != "codex":
            fields["jsonrpc"] = "2.0"
        self.turn.send(fields)

    def call(self, method: str, **params) -> dict:
        self.number += 1
        self.send(id=self.number, method=method, params=params)
        while True:
            m = self.turn.read()
            if "method" in m:
                self.receive(m)
            elif m.get("id") == self.number:
                if "error" in m:
                    if self.turn.agent != "codex" and m["error"].get("code") == -32000:  # ACP auth_required
                        raise Failed(sign_in(self.turn.agent))
                    if self.turn.session and not self.live and NOT_FOUND.search(m["error"]["message"]):
                        raise self.turn.gone()
                    self.turn.failed(m["error"]["message"])
                return m["result"]

    def request(self, method: str, p: dict) -> dict | None:
        """The result of what the agent asks for, or None when this is not supported."""
        raise NotImplementedError

    def update(self, method: str, p: dict) -> None:
        """Take what the agent tells."""
        raise NotImplementedError

    def receive(self, m: dict) -> None:
        method, params = m["method"], m.get("params") or {}
        if "id" in m:
            result = self.request(method, params) if self.live else None
            if result is None:
                self.send(id=m["id"], error={"code": -32601, "message": "Method not supported"})
            else:
                self.send(id=m["id"], result=result)
        elif self.live:
            self.update(method, params)


NAMING = """You name conversations. You are given the first message of one, which is for someone else to answer.
Give its subject in 2 to 5 words, in the message's language and in sentence case."""


class Codex(RPC):
    def hello(self) -> None:
        self.call("initialize", clientInfo=self.info, capabilities={"experimentalApi": True})
        self.send(method="initialized")

    def forget(self) -> None:
        self.hello()
        self.call("thread/delete", threadId=self.turn.session)

    def models(self) -> tuple[list[dict], str]:
        self.hello()
        found = self.call("model/list")["data"]
        config = self.call("config/read", cwd=str(self.turn.folder))["config"]
        return (
            [
                offer(
                    m["model"],
                    m["displayName"],
                    m.get("description", ""),
                    "",
                    [e["reasoningEffort"] for e in m.get("supportedReasoningEfforts", [])],
                    config.get("model_reasoning_effort") or m.get("defaultReasoningEffort"),
                )
                for m in found
            ],
            config.get("model") or next((m["model"] for m in found if m["isDefault"]), ""),
        )

    def answer(self) -> None:
        turn = self.turn
        self.hello()
        config = {
            "web_search": "live" if turn.web else "disabled",
            "features": {"multi_agent": False},
            "mcp_servers": {},
        }
        # Its sandbox holds what it runs to the folder, and its reviewer, a model, decides on the rest.
        closed = (
            turn.folder / LOGIN
        ).is_dir() and os.name != "nt"  # its sandbox on Windows may run nothing with such a rule
        if closed:
            config["permissions"] = {
                "compendium": {
                    "extends": ":read-only" if turn.schema else ":workspace",
                    "filesystem": {":workspace_roots": {LOGIN: "deny"}},
                }
            }
        access = (
            {"permissions": "compendium"} if closed else {"sandbox": "read-only" if turn.schema else "workspace-write"}
        )
        params = (
            {
                "cwd": str(turn.folder),
                **access,
                "approvalPolicy": "on-request",
                "approvalsReviewer": "auto_review",
                "config": config,
                "developerInstructions": turn.instructions + skill(),
            }
            if not turn.schema
            else {
                "cwd": str(turn.folder),
                **access,
                "approvalPolicy": "never",
                "ephemeral": True,
                "config": config | {"project_doc_max_bytes": 0},
                "baseInstructions": turn.instructions,
            }
        )
        r = (
            self.call("thread/resume", threadId=turn.session, **params)
            if turn.session
            else self.call("thread/start", **params)
        )
        if closed and (r.get("activePermissionProfile") or {}).get("id") != "compendium":
            raise Failed("Update Codex: run `codex update`.")
        self.session = r["thread"]["id"]
        turn.on({"session": self.session})
        self.changes = {}
        self.message = self.done = self.naming = None
        self.live = True
        self.call(
            "turn/start",
            threadId=self.session,
            input=[
                *({"type": "localImage", "path": str(p)} for p in turn.pictures),
                {"type": "text", "text": turn.text},
            ],
            **({"outputSchema": turn.schema} if turn.schema else {}),
            **({"model": turn.model} if turn.model else {}),
            **({"effort": turn.effort} if turn.effort else {}),
        )
        if turn.unnamed:
            self.name()
        while not self.done:
            self.receive(turn.read())
        if self.done["status"] != "completed":
            error = self.done.get("error") or {}
            if error.get("codexErrorInfo") == "usageLimitExceeded" and not turn.full:
                # The last update before it stops can say 99%. Without this one the student sees no time,
                # but still sees why it stopped.
                with contextlib.suppress(Failed):
                    self.limits(self.call("account/rateLimits/read"))
            turn.failed(error.get("message", ""))

    def limits(self, p: dict) -> None:
        for key in ("primary", "secondary"):
            if w := p["rateLimits"].get(key):
                self.turn.limit(w["usedPercent"], w.get("windowDurationMins"), w.get("resetsAt"))

    def name(self) -> None:
        """Codex names only its own apps' conversations: they ask the small Luna model in a thread that
        is not kept, while the answer is written. Do the same with the latest Luna, which is listed
        first. Without one there is no title, as a larger model costs more than a title is worth."""
        try:
            model = next((m["model"] for m in self.call("model/list")["data"] if "luna" in m["model"]), None)
            if model:
                config = {
                    "web_search": "disabled",
                    "features": {"multi_agent": False},
                    "mcp_servers": {},
                    "project_doc_max_bytes": 0,
                }
                self.naming = self.call(
                    "thread/start",
                    cwd=str(self.turn.folder),
                    ephemeral=True,
                    model=model,
                    sandbox="read-only",
                    approvalPolicy="never",
                    config=config,
                    baseInstructions=NAMING,
                )["thread"]["id"]
                self.call(
                    "turn/start",
                    threadId=self.naming,
                    effort="low",
                    input=[{"type": "text", "text": f"<message>\n{self.turn.unnamed}\n</message>"}],
                    outputSchema={
                        "type": "object",
                        "properties": {"title": {"type": "string"}},
                        "required": ["title"],
                        "additionalProperties": False,
                    },
                )
        except Failed:  # the answer matters, not its title
            pass

    def request(self, method: str, p: dict) -> dict | None:
        """What its reviewer leaves to the student."""
        turn, always = self.turn, None
        if method == "item/commandExecution/requestApproval":
            command = p.get("command") or ""
            if allowed_command(command, turn.folder, wrapped=True, cwd=p.get("cwd")) and not (
                p.get("networkApprovalContext") or p.get("additionalPermissions")
            ):
                return {"decision": "accept"}
            always = p.get("proposedExecpolicyAmendment")
            shell = re.fullmatch(r"(?:/usr)?/bin/(?:ba|z)?sh -l?c (.+)", command, re.S)
            wants = "run a command", " ".join(shlex.split(shell[1])) if shell else command or p.get("reason") or ""
        elif method == "item/fileChange/requestApproval":
            wants = "change files", "\n".join(self.changes.get(p["itemId"]) or []) or p.get("reason") or ""
        elif method == "item/permissions/requestApproval":
            return {"permissions": {}, "scope": "turn"}
        else:
            return None
        answer = turn.allow(*wants, " ".join(always) if always else None)
        if answer == "always":
            return {"decision": {"acceptWithExecpolicyAmendment": {"execpolicy_amendment": always}}}
        return {"decision": "accept" if answer == "once" else "decline"}

    def update(self, method: str, p: dict) -> None:
        turn = self.turn
        if (
            self.naming
            and p.get("threadId") == self.naming
            and method == "item/completed"
            and p["item"]["type"] == "agentMessage"
        ):
            with contextlib.suppress(ValueError, TypeError, KeyError):
                turn.name(json.loads(p["item"]["text"])["title"])
        if p.get("threadId", self.session) != self.session:
            return
        if method == "turn/completed":
            self.done = p["turn"]
        elif method == "account/rateLimits/updated":
            self.limits(p)
        elif method == "item/agentMessage/delta":
            turn.say(p["delta"], self.message != p["itemId"])
            self.message = p["itemId"]
        elif method in ("item/started", "item/completed"):
            item = p["item"]
            key, kind = item["id"], item["type"]
            if kind == "agentMessage" and method == "item/completed" and key != self.message:
                if turn.questions and item.get("questions"):  # it does not wait: the answers are the next message
                    turn.on(
                        posed(
                            [
                                {
                                    "question": q["title"],
                                    "options": [{"label": o, "about": ""} for o in q.get("options") or []],
                                    "several": True,
                                }
                                for q in item["questions"]
                            ]
                        )
                    )
                else:
                    turn.say(item["text"], True)
            if kind == "fileChange":
                paths = []
                for change in item["changes"]:
                    paths.append(change["path"])
                    if target := change["kind"].get("move_path"):
                        paths.append(target)
                self.changes[key] = turn.edits[key] = paths
                if item["status"] == "completed":
                    turn.wrote(key)
                label = "Edit " + ", ".join(Path(path).name for path in paths)
            elif kind == "commandExecution":
                actions = item.get("commandActions") or []
                action = actions[0] if actions else {}
                label = title(action.get("type"), action)
                if not label:
                    label = "Run Compendium" if "compendium " in item["command"] else "Run a command"
            else:
                return
            state = "running" if method == "item/started" else "done" if item["status"] == "completed" else "failed"
            turn.step(key, state, label)


REFUSED = "The student did not allow this. Do not try it again. Go on without it, or say what you could not do."
NO_TOOLS = "You cannot use tools here. Everything there is to know is in the first message. Reply now with only the JSON object it asks for."


class ACP(RPC):
    """OpenCode and Antigravity. Ignore history replayed while loading the session."""

    def hello(self) -> dict:
        return self.call(
            "initialize",
            protocolVersion=1,
            clientInfo=self.info,
            clientCapabilities={"elicitation": {"form": {}}} if self.turn.questions else {},
        )["agentCapabilities"]

    def setting(self, session: dict, category: str) -> dict:
        return next(
            (o for o in session.get("configOptions") or [] if o.get("category") == category and o["type"] == "select"),
            {},
        )

    def choose(self, setting: dict, value: str) -> dict:
        """Give a setting a value, and give the session's settings as they then are."""
        return self.call("session/set_config_option", sessionId=self.session, configId=setting["id"], value=value) or {}

    def offered(self, session: dict) -> tuple[list[dict], dict]:
        """The models a session offers, and the setting that holds the one in use. Antigravity
        lists a model again with each effort it can be asked for, as model-effort. Its
        thought_level setting has only the efforts of the model in use."""
        setting, level = self.setting(session, "model"), self.setting(session, "thought_level").get("currentValue", "")
        variants = {m["modelId"] for m in (session.get("models") or {}).get("availableModels", [])}
        found = []
        for o in setting.get("options", []):
            for m in o.get("options", [o]):
                group, _, name = m["name"].rpartition(" / ")
                found.append(
                    offer(
                        m["value"],
                        name,
                        m.get("description") or "",
                        o["name"] if "options" in o else group,
                        [e for e in EFFORTS if f"{m['value']}-{e}" in variants],
                        level,
                    )
                )
        return found, setting

    def forget(self) -> None:
        if "delete" not in self.hello().get("sessionCapabilities", {}):
            raise Failed
        self.call("session/delete", sessionId=self.turn.session)

    def models(self) -> tuple[list[dict], str]:
        self.hello()
        session = self.call("session/new", cwd=str(self.turn.folder), mcpServers=[])
        self.turn.on({"session": session["sessionId"]})
        found, setting = self.offered(session)
        return found, setting.get("currentValue", "")

    def answer(self) -> None:
        turn = self.turn
        caps = self.hello()
        params = {"cwd": str(turn.folder), "mcpServers": []}
        if turn.session:
            session = self.resumed(caps, params)
            self.session = turn.session
        else:
            session = self.call("session/new", **params)
            self.session = session["sessionId"]
        turn.on({"session": self.session})
        found, setting = self.offered(session or {})
        if turn.model and turn.model != setting.get("currentValue"):
            if turn.model not in [m["id"] for m in found]:
                raise Failed(f"{AGENTS[turn.agent][0]} no longer offers this model. Choose another.")
            session = self.choose(setting, turn.model)
        level = self.setting(session or {}, "thought_level")
        if (
            turn.effort
            and turn.effort != level.get("currentValue")
            and turn.effort in [o["value"] for o in level.get("options", [])]
        ):
            self.choose(level, turn.effort)
        if turn.agent == "antigravity" and not turn.schema:
            self.call("session/set_mode", sessionId=self.session, modeId="auto")
        self.live = True
        self.tools = {}
        self.new = False
        # The instructions stay in the conversation. The question comes first, as Antigravity names it after its beginning.
        texts = [turn.text, turn.instructions + ("" if turn.session else skill())]
        shown = []
        if turn.schema:
            texts = [
                f"{turn.instructions}\n\nReply with only a JSON object of this JSON Schema, and no other text:\n{json.dumps(turn.schema)}\n\n{turn.text}"
            ]
            if turn.pictures and not caps.get("promptCapabilities", {}).get("image"):
                raise Failed(f"{AGENTS[turn.agent][0]} cannot look at photos. Choose another agent, or paste the text.")
            shown = [{"type": "image", "mimeType": "image/jpeg", "data": encoded(p)} for p in turn.pictures]
        for _ in range(5):
            self.refused = False
            r = self.call(
                "session/prompt",
                sessionId=self.session,
                prompt=[*shown, *({"type": "text", "text": text} for text in texts)],
            )
            # An agent may end its turn at a refusal without a word, so it hears of it as the next prompt.
            if r["stopReason"] != "end_turn" and not self.refused:
                turn.failed(r["stopReason"])
            if not self.refused:
                return
            texts, shown = [NO_TOOLS if turn.schema else REFUSED], []
        raise Failed(f"{AGENTS[turn.agent][0]} kept trying what was not allowed. Try asking in another way.")

    def resumed(self, caps: dict, params: dict) -> dict:
        """Go on with the session. Antigravity says only when loading it that it is gone."""
        ways = ["session/resume"] * ("resume" in caps.get("sessionCapabilities", {}))
        ways += ["session/load"] * bool(caps.get("loadSession"))
        for way in ways:
            try:
                return self.call(way, sessionId=self.turn.session, **params)
            except Failed:
                if way == ways[-1]:
                    raise
        raise Failed("This agent cannot continue the conversation. Start a new one.")

    def form(self, fields: dict) -> dict:
        """Put a form to the student, and give what they filled in. A question is a field with choices, and
        what they write goes in the text field named after it (q1 and q1_other)."""
        asked, own = [], {}
        for key, f in fields.items():
            choices = [(o["const"], o) for o in f.get("oneOf") or (f.get("items") or {}).get("anyOf") or []]
            if of := next((q for q, _, _ in asked if key.startswith(q + "_")), None):
                own[of] = key
            else:
                asked.append((key, f, choices))
        given = self.turn.pose(
            [
                {
                    "question": f.get("description") or f.get("title") or key,
                    "several": f["type"] == "array",
                    "options": [
                        {"label": o.get("title") or value, "about": o.get("description") or ""} for value, o in choices
                    ],
                }
                for key, f, choices in asked
            ]
        )
        filled = {}
        for (key, f, choices), a in zip(asked, given, strict=True):
            picked, typed = [choices[i][0] for i in a["picked"]], a["typed"] or (SKIPPED if not a["picked"] else "")
            if picked:
                filled[key] = picked if f["type"] == "array" else picked[0]
            if typed and (key in own or not choices):
                filled[own.get(key, key)] = typed
        return filled

    def request(self, method: str, p: dict) -> dict | None:
        if method == "elicitation/create" and self.turn.questions and p.get("mode") == "form":
            return {"action": "accept", "content": self.form(p["requestedSchema"]["properties"])}
        if method != "session/request_permission":
            return None
        call = self.tools.get(p["toolCall"]["toolCallId"], {}) | p["toolCall"]
        args, options = call.get("rawInput") or {}, {o["kind"]: o["optionId"] for o in reversed(p["options"])}
        command = command_of(args)
        if self.turn.schema:
            answer = "no"
        elif command and allowed_command(
            command, self.turn.folder, cwd=args.get("cwd") or args.get("workdir") or args.get("Cwd")
        ):
            answer = "once"
        else:
            path = (call.get("locations") or [{}])[0].get("path", "")
            answer = self.turn.allow(
                *wanted(call.get("kind") or "", args, self.turn.folder, path, call.get("title") or "a tool"),
                "" if "allow_always" in options else None,
            )  # it does not say what that covers
        self.refused = self.refused or answer == "no"
        chosen = options.get({"once": "allow_once", "always": "allow_always", "no": "reject_once"}[answer])
        return {"outcome": {"outcome": "selected", "optionId": chosen} if chosen else {"outcome": "cancelled"}}

    def update(self, method: str, p: dict) -> None:
        if method != "session/update" or p["sessionId"] != self.session:
            return
        u = p["update"]
        kind = u["sessionUpdate"]
        if kind == "agent_message_chunk" and u["content"]["type"] == "text":
            self.turn.say(u["content"]["text"], self.new)
            self.new = self.refused = False
        elif kind == "session_info_update":
            self.turn.name(u.get("title"))
        elif kind in ("tool_call", "tool_call_update"):
            key = u["toolCallId"]
            call = self.tools[key] = self.tools.get(key, {}) | u
            state = {"completed": "done", "failed": "failed"}.get(call.get("status"), "running")
            place = (call.get("locations") or [{}])[0].get("path")
            args = call.get("rawInput") or {}
            label = title(call.get("kind"), args, place) or title(call.get("name"), args) or call.get("title")
            if {"edit", "write"} & {call.get("kind"), call.get("name")}:
                self.turn.edits[key] = [path_of(args), *(at.get("path") for at in call.get("locations") or [])]
                if state == "done":
                    self.turn.wrote(key)
            self.turn.step(key, state, label)
            self.new = True
