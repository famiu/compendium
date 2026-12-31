"""Ask, with a small program in place of each agent. No accounts or sockets."""

import datetime
import html
import io
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
from email.message import Message
from pathlib import Path
from unittest import mock
from urllib.parse import quote

from compendium import agents
from compendium.engine import engine
from compendium.library import ask, server

FAKE = r'''
import json, os, queue, sys, threading, time, uuid
from pathlib import Path

agent, *args = sys.argv[1:]
sessions = Path(os.environ["CLAUDE_CONFIG_DIR"], "projects", agent)
def saved(key):
    return sessions / f"{key}.jsonl"
if args[0] == "conversations":
    assert args[1:3] == ["clean", "--yes"] and len(args) == 4
    if not saved(args[3]).exists():
        sys.exit(f'Error: conversation "{args[3]}" not found')
    if "stuck" in os.environ:
        sys.exit("Error: the database is locked")
    saved(args[3]).unlink()
    sys.exit()
if args[0] in ("auth", "login"):
    print(json.dumps({"loggedIn": "signed-out" not in os.environ}))
    sys.exit(int("signed-out" in os.environ))
if "--help" in args:
    print("  acp    Start ACP")
    sys.exit()

session = str(uuid.uuid4())
def begin(key=None):
    """Start a session, or go on with one unless it is gone."""
    global session
    session = key or session
    if key and not saved(key).exists():
        return False
    sessions.mkdir(parents=True, exist_ok=True)
    saved(session).touch()
    return True
answering = False
def read():
    m = json.loads(input())
    if agent == "codex" and answering and "method" in m:  # it asks for a title beside the answer
        p = m["params"]
        if m["method"] == "model/list":
            reply(m, data=[dict(model=n) for n in ("huge", "gpt-9-luna", "gpt-8-luna") if "no-luna" not in os.environ or n == "huge"])
        elif m["method"] == "thread/start":
            assert p["model"] == "gpt-9-luna" and p["ephemeral"]
            reply(m, thread=dict(id="naming"))
        else:
            assert m["method"] == "turn/start" and p["threadId"] == "naming" and p["effort"] == "low"
            reply(m, turn=dict(id="two"))
            title = "not a title" if "Explain" not in p["input"][0]["text"] else json.dumps(dict(title="Named by codex"))
            send(method="item/completed", params=dict(threadId="naming", item=dict(type="agentMessage", id="3", text=title)))
            send(method="turn/completed", params=dict(threadId="naming", turn=dict(status="failed")))
        return read()
    return m

def send(**m):
    print(json.dumps(m), flush=True)

def request(method):
    m = read()
    assert m["method"] == method
    assert ("jsonrpc" in m) == (agent != "codex")
    return m

def reply(m, **result):
    send(id=m["id"], result=result)

def update(**u):
    send(method="session/update", params=dict(sessionId=session, update=u))

SAID = """

You have [Theirs](Terms/01.%20Fall%202030/Chemistry/Theirs.md) too.

[Shell](Terms/01.%20Fall%202030/Chemistry/Shell.md)"""
def drawing(text):
    """An answer with diagrams that cannot be drawn, and its corrections, right at the fix the student's text names."""
    fixes = Path("fixes")
    if text.startswith("Draw"):
        fixes.write_text(text.split()[-1])
        return ("Look:\n\n- ```dot Heap\n  bad one\n  ```\n\nand\n\n", "```dot\ndigraph { ok }\n```\n\n```dot\nbad two\n```\n\nDone.")
    assert "bad one" in text and "bad two" in text and "digraph { ok }" not in text and "Error" in text
    left = int(fixes.read_text()) - 1
    fixes.write_text(str(left))
    if left:
        return ("Sorry, I cannot.",)
    return ("Here:\n\n```dot Heap\ndigraph { one }\n```\n\n", "```dot\ndigraph { two }\n```")
def parts(text):
    if text.startswith(("Draw", "These diagrams")):
        return drawing(text)
    return ("café", "!") + (SAID,) * text.startswith("Beside the student")

def pause(text):
    if text.endswith("crash"):
        sys.exit(2)
    if text.endswith("wait"):
        time.sleep(30)

MODELS = [dict(id="model", category="model", type="select", currentValue="p/small",
               options=[dict(value="p/small", name="P / Small"), dict(value="p/big", name="P / Big")])]
LEVEL = dict(id="level", category="thought_level", type="select", currentValue="high",
             options=[dict(value="low", name="Low"), dict(value="high", name="High")])
offered = dict(configOptions=MODELS)
if agent == "antigravity":
    offered = dict(configOptions=MODELS + [LEVEL],
                   models=dict(availableModels=[dict(modelId=f"p/{m}-{e}") for m in ("small", "big") for e in ("high", "low")]))

GOOD = """version: 2
title: Rates
sections: [{questions: [{id: a, question: "What is 1 + 1?", answer: "2", wrong: ["1", "3"]}]}]
"""
def write(file, text, told=True):
    """Write a file with a tool, which the agent's program reports, or with a shell command, which it does not."""
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    if told:
        wrote.append(str(file.resolve()))
wrote, THEIRS = [], "Terms/01. Fall 2030/Chemistry/Theirs.md"
GUIDE = "---\ntitle: Heat\ncourse: Chemistry\nkind: Guide\ndate: 2030-10-02\nsources: [Slides]\n---\n\nHeat flows.\n"
def quiz(text):
    """Make a quiz the Library cannot show, and mend it at the fix the student's text names."""
    course, fixes = Path("Terms/01. Fall 2030/Chemistry"), Path("fixes")
    file = course / "Practice/2030-10-02 Rates.yaml"
    if text == "Put a quiz elsewhere":
        write(course / "Quizzes/Heat.yaml", GOOD)
        write(course / "Quizzes/2030-10-03 Light.yaml", GOOD)
    elif text.startswith("Beside the student"):
        write(course / "Mine.md", GUIDE)
        write(course / "Shell.md", GUIDE, False)
        write(course / "Theirs.md", GUIDE, False)
        (course / "Practice").mkdir(exist_ok=True)
        (course / "Practice/2030-10-04 Theirs.yaml").write_text("version: 2")
        (course / "Practice/2030-10-01 Old.yaml").write_text("version: 2")
    elif text.startswith("Make a quiz"):
        fixes.write_text(text.split()[-1])
        write(file, "version: 2")
    elif text.startswith("Compendium cannot show"):
        assert "Rates.yaml" in text and "sections" in text
        left = int(fixes.read_text()) - 1
        fixes.write_text(str(left))
        if not left:
            write(file, GOOD)

if agent == "claude":
    first = read()
    if first["type"] == "control_request":
        reply = lambda m, **r: send(type="control_response", response=dict(response=r))
        reply(first, models=[dict(value="default", resolvedModel="small-1", displayName="Default"),
                             dict(value="small", resolvedModel="small-1", displayName="Small"),
                             dict(value="big", resolvedModel="big-1", displayName="Big", overflow=True, supportedEffortLevels=["low", "high", "other"])])
        assert read()["request"]["subtype"] == "get_settings"
        reply(first, applied=dict(model="big-1", effort="high"))
        sys.exit()
    assert "--strict-mcp-config" in args and "auto" in args and "--permission-prompt-tool" in args
    assert "# Compendium" in args[args.index("--append-system-prompt") + 1]
    text = first["message"]["content"]
    lines, titles = queue.Queue(), []
    threading.Thread(target=lambda: [lines.put(json.loads(line)) for line in sys.stdin], daemon=True).start()
    try:
        titles.append(lines.get(timeout=.3)["request"])
    except queue.Empty:
        pass
    quiz(text)
    assert (args[args.index("--model") + 1] == "big") if text.endswith("with big") else "--model" not in args
    assert not text.endswith("with big") or args[args.index("--effort") + 1] == "high"
    resumed = args[args.index("--resume") + 1] if "--resume" in args else None
    if not begin(resumed):
        send(type="result", subtype="error_during_execution", is_error=True, startup_failure_reason="resume_target_not_found")
        sys.exit(1)
    assert resumed or not text.endswith("again")
    send(type="system", subtype="init", session_id=session)
    for t in titles:
        assert t["subtype"] == "generate_session_title"
        send(type="control_response", response=dict(subtype="success", response=dict(title="Named by claude")) if "Explain" in t["description"]
             else dict(subtype="error", error="No title"))
    send(type="assistant", message=dict(content=[dict(type="tool_use", name="Read", id="1",
                                                       input=dict(file_path="Notes.md"))]))
    send(type="user", message=dict(content=[dict(type="tool_result", tool_use_id="1")]))
    send(type="rate_limit_event", rate_limit_info=dict(unifiedWindows={"five_hour": dict(utilization=0.2, resetsAt=50)}))
    for n, path in enumerate(wrote):  # the last by a subagent
        by = dict(parent_tool_use_id="1") if n and path == wrote[-1] else {}
        send(type="assistant", message=dict(content=[dict(type="tool_use", name="Write", id=f"w{n}", input=dict(file_path=path))]), **by)
        send(type="user", message=dict(content=[dict(type="tool_result", tool_use_id=f"w{n}")]), **by)
    if text.startswith("Beside"):  # one it was not allowed to write, and one it only read
        for n, (name, error) in enumerate([("Write", True), ("Read", False)]):
            send(type="assistant", message=dict(content=[dict(type="tool_use", name=name, id=f"r{n}", input=dict(file_path=THEIRS))]))
            send(type="user", message=dict(content=[dict(type="tool_result", tool_use_id=f"r{n}", is_error=error)]))
    if text.startswith("Push"):
        rule = [dict(type="addRules", rules=[dict(toolName="Bash", ruleContent="git push *")], destination="localSettings")]
        send(type="control_request", request_id="p", request=dict(subtype="can_use_tool", tool_name="Bash",
             input=dict(command="git push"), permission_suggestions=rule))
        r = lines.get()["response"]
        assert r["request_id"] == "p"
        Path("answer").write_text(r["response"]["behavior"] + ("" if "updatedPermissions" not in r["response"] else " always"))
    if text.startswith("Ask me"):
        assert "AskUserQuestion" in args[args.index("--tools") + 1]
        asked = [dict(question="Which exam?", options=[dict(label="Midterm", description="In May"), dict(label="Final", description="")], multiSelect=False),
                 dict(question="Which topics?", options=[dict(label="Rates"), dict(label="Heat")], multiSelect=True), dict(question="How long?", options=[dict(label="Short")])]
        send(type="control_request", request_id="q", request=dict(subtype="can_use_tool", tool_name="AskUserQuestion", input=dict(questions=asked)))
        Path("answer").write_text(json.dumps(lines.get()["response"]["response"]["updatedInput"]["answers"]))
    for part in parts(text):
        send(type="stream_event", event=dict(type="content_block_delta", delta=dict(type="text_delta", text=part)))
        pause(text)
    send(type="result", subtype="success", result="café!")
    sys.exit()

m = request("initialize")
assert m["params"]["clientInfo"]["name"] == "compendium"
if agent == "codex":
    reply(m)
    request("initialized")
    m = read()
    p = m["params"]
    if m["method"] == "model/list":
        reply(m, data=[dict(model=n, displayName=n.title(), isDefault=n == "small", defaultReasoningEffort="high",
                            supportedReasoningEfforts=[dict(reasoningEffort=e) for e in ("low", "high", "ultra")]) for n in ("small", "big")])
        reply(request("config/read"), config=dict(model=None))
        sys.exit()
    if m["method"] in ("thread/delete", "thread/resume") and not begin(p["threadId"]):
        send(id=m["id"], error=dict(code=-32600, message="no rollout found for thread id " + session))
        sys.exit()
    if m["method"] == "thread/delete":
        if "stuck" in os.environ:
            send(id=m["id"], error=dict(code=-32603, message="database is locked"))
            sys.exit()
        saved(session).unlink()
        reply(m)
        sys.exit()
    assert (p["sandbox"], p["approvalPolicy"], p["approvalsReviewer"]) == ("workspace-write", "on-request", "auto_review")
    assert p["config"]["web_search"] == "disabled" and "model" not in p and "# Compendium" in p["developerInstructions"]
    resumed = m["method"] == "thread/resume"
    begin()
    reply(m, thread=dict(id=session))
    m = request("turn/start")
    text = m["params"]["input"][0]["text"]
    assert not text.endswith("again") or resumed
    assert (m["params"].get("model"), m["params"].get("effort")) == (("big", "high") if text.endswith("with big") else (None, None))
    reply(m, turn=dict(id="one"))
    answering = True
    def approval(command):
        send(method="item/commandExecution/requestApproval", id=8, params=dict(command=command, cwd=os.getcwd(), proposedExecpolicyAmendment=["git", "push"]))
        return read()["result"]["decision"]
    for command in ("degree status .", "term check .", "document x.md", "--help"):  # it asks for a title meanwhile
        assert approval("compendium " + command) == "accept"
    if text.startswith("Push"):
        Path("answer").write_text(json.dumps(approval("/bin/bash -lc 'git push'")))
    if text.startswith("Ask me"):
        asked = [dict(title="Which exam?", options=["Midterm", "Final"]), dict(title="Which topics?", options=["Rates", "Heat"]), dict(title="How long?", options=["Short"])]
        send(method="item/completed", params=dict(item=dict(type="agentMessage", id="0", text="Which exam?", questions=asked)))
    elif text.startswith("Which exam?"):
        assert resumed
        Path("answer").write_text(text)
    item = dict(type="commandExecution", id="1", command="cat Notes.md",
                commandActions=[dict(type="read", path="Notes.md")])
    send(method="item/started", params=dict(item=item))
    send(method="item/completed", params=dict(item=dict(item, status="completed")))
    quiz(text)
    for paths, status in (wrote, "completed"), ([THEIRS] * text.startswith("Beside"), "failed"):
        item = dict(type="fileChange", id=status, changes=[dict(path=path, kind=dict(type="add")) for path in paths])
        if paths:
            send(method="item/started", params=dict(item=dict(item, status="inProgress")))
            send(method="item/completed", params=dict(item=dict(item, status=status)))
    send(method="account/rateLimits/updated", params=dict(rateLimits=dict(
        primary=dict(usedPercent=20, windowDurationMins=300, resetsAt=50))))
    for part in parts(text):
        send(method="item/agentMessage/delta", params=dict(delta=part, itemId="2"))
        pause(text)
    send(method="item/completed", params=dict(item=dict(type="agentMessage", id="2", text="café!")))
    if text == "Use it up":  # the last update it sends says there is some left
        send(method="turn/completed", params=dict(turn=dict(status="failed", error=dict(
            message="You've hit your usage limit.", codexErrorInfo="usageLimitExceeded"))))
        answering = False
        m = read()
        assert m["method"] == "account/rateLimits/read"
        reply(m, rateLimits=dict(primary=dict(usedPercent=100, windowDurationMins=300, resetsAt=4000000000), secondary=None))
        sys.exit()
    send(method="turn/completed", params=dict(turn=dict(status="completed")))
else:
    if agent == "opencode":
        cfg = json.loads(os.environ["OPENCODE_CONFIG_CONTENT"])
        assert cfg["model"] == "my-choice" and cfg["permissions"][0]["effect"] == "ask"
    reply(m, agentCapabilities=dict(loadSession=True, sessionCapabilities=dict(delete={}) if agent == "opencode" else dict(resume={})))
    m = read()
    if m["method"] == "session/delete":
        assert agent == "opencode"
        if "stuck" in os.environ:
            send(id=m["id"], error=dict(code=-32603, message="database is locked"))
        else:
            saved(m["params"]["sessionId"]).unlink(missing_ok=True)
            reply(m)
        sys.exit()
    resumed = m["method"] != "session/new"
    if resumed and not begin(m["params"]["sessionId"]):
        if agent == "antigravity":
            assert m["method"] == "session/resume"
            send(id=m["id"], error=dict(code=-32603, message=f"Failed to read session {session}; retry, or load it with session/load"))
            m = request("session/load")
        send(id=m["id"], error=dict(code=-32002, message="Session not found: " + session))
        sys.exit()
    begin()
    if resumed:
        update(sessionUpdate="agent_message_chunk", content=dict(type="text", text="old"))
    if "acp-login" in os.environ:
        send(id=m["id"], error=dict(code=-32000, message="Authentication required"))
        sys.exit()
    reply(m, sessionId=session, **offered)
    m = read()
    chose = m["method"] == "session/set_config_option"
    if chose:
        assert m["params"] == dict(sessionId=session, configId="model", value="p/big")
        reply(m, **offered)
        m = read()
        if agent == "antigravity":
            assert m["params"] == dict(sessionId=session, configId="level", value="low")
            reply(m, **offered)
            m = read()
    if agent == "antigravity":
        assert (m["method"], m["params"]["modeId"]) == ("session/set_mode", "auto")
        reply(m)
        m = read()
    assert m["method"] == "session/prompt"
    text, told = (part["text"] for part in m["params"]["prompt"])
    assert chose == text.endswith("with big")
    assert "SKILL.md" in told and (not text.endswith("again") or resumed)
    assert ("# Compendium" in told) != resumed  # the skill is sent once
    if "Explain" in text or resumed:
        update(sessionUpdate="session_info_update", title="Too late" if resumed else " Named by\n" + agent)
    def permission(command):
        options = [dict(kind="allow_once", optionId="yes"), dict(kind="reject_once", optionId="no")]
        if agent == "opencode":
            options.append(dict(kind="allow_always", optionId="always"))
        send(id=9, method="session/request_permission", params=dict(sessionId=session,
             toolCall=dict(toolCallId="0", kind="execute", rawInput=dict(command=command)), options=options))
        return read()["result"]["outcome"]["optionId"]
    assert permission("compendium degree status .") == "yes"
    if text.startswith("Push"):
        answer = permission("git push")
        Path("answer").write_text(answer)
        if answer == "no":  # it ends without a word
            reply(m, stopReason="cancelled" if agent == "opencode" else "end_turn")
            m = read()
            assert "did not allow" in m["params"]["prompt"][0]["text"]
    if text.startswith("Ask me"):
        pick = lambda *names: [dict(const=str(i), title=name) for i, name in enumerate(names)]
        send(id=10, method="elicitation/create", params=dict(sessionId=session, mode="form", requestedSchema=dict(type="object", properties=dict(
            q1=dict(type="string", title="Which exam?", oneOf=pick("Midterm", "Final")), q1_other=dict(type="string", title="Other"),
            q2=dict(type="array", title="Topics", description="Which topics?", items=dict(anyOf=pick("Rates", "Heat"))), q2_other=dict(type="string", title="Other"),
            q3=dict(type="string", title="How long?", oneOf=pick("Short")), q3_other=dict(type="string", title="Other")))))
        r = read()["result"]
        assert r["action"] == "accept"
        Path("answer").write_text(json.dumps(r["content"]))
    update(sessionUpdate="tool_call", toolCallId="1", kind="read", title="read", rawInput=dict(filePath="Notes.md"))
    update(sessionUpdate="tool_call_update", toolCallId="1", status="completed")
    quiz(text)
    for n, (path, status) in enumerate([(path, "completed") for path in wrote] + [(THEIRS, "failed")] * text.startswith("Beside")):
        update(sessionUpdate="tool_call", toolCallId=f"w{n}", kind="edit", title="write", status="pending")
        update(sessionUpdate="tool_call_update", toolCallId=f"w{n}", status=status, **(
            dict(rawInput=dict(filePath=path)) if agent == "opencode" else dict(locations=[dict(path=path)])))
    for part in parts(text):
        update(sessionUpdate="agent_message_chunk", content=dict(type="text", text=part))
        pause(text)
    reply(m, stopReason="end_turn")
'''


READER = r"""
import json, sys
from pathlib import Path

if "--help" in sys.argv:
    sys.exit()
session = "ses_madeUp0123456789"
if "conversations" in sys.argv:
    Path("forgotten").write_text(" ".join(sys.argv[1:]))
    sys.exit()
def read():
    return json.loads(input())
def send(**m):
    print(json.dumps(dict(jsonrpc="2.0", **m)), flush=True)
def update(**u):
    send(method="session/update", params=dict(sessionId=session, update=u))
def say(text):
    update(sessionUpdate="agent_message_chunk", content=dict(type="text", text=text))

send(id=read()["id"], result=dict(agentCapabilities=dict(promptCapabilities=dict(image=True), sessionCapabilities=dict(delete={}))))
m = read()
if m["method"] == "session/delete":
    Path("forgotten").write_text(m["params"]["sessionId"])
send(id=m["id"], result=dict(sessionId=session))
prompts, tries = [], int(Path("tries").read_text())
while True:
    m = read()
    prompts.append([part["type"] for part in m["params"]["prompt"]])
    Path("prompts").write_text(json.dumps(prompts))
    if len(prompts) > tries:
        say('{"lines": ["kept"]}')
        send(id=m["id"], result=dict(stopReason="end_turn"))
        continue
    say('I will look first. {"lines": ["draft"]}')
    for n, (kind, args) in enumerate([("read", dict(path="Notes.md")), ("execute", dict(command="compendium degree status ."))]):
        update(sessionUpdate="tool_call", toolCallId=str(n), kind=kind, title=kind, rawInput=args)
        send(id=9, method="session/request_permission", params=dict(sessionId=session, toolCall=dict(toolCallId=str(n), kind=kind, rawInput=args),
             options=[dict(kind="allow_once", optionId="yes"), dict(kind="allow_always", optionId="always"), dict(kind="reject_once", optionId="no")]))
        assert read()["result"]["outcome"]["optionId"] == "no"
    send(id=m["id"], result=dict(stopReason="cancelled"))
"""


class Replies(unittest.TestCase):
    """An agent that tries to use tools in a turn with a schema."""

    def reply(self, tries, agent="opencode"):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp).resolve()
            fake, photo = data / "agent.py", data / "photo.jpg"
            fake.write_text(READER, encoding="utf-8")
            photo.write_bytes(b"x")
            (data / "tries").write_text(str(tries))
            turn = agents.Turn(
                agent, data, "Mnemonics", None, "Make lines.", None, schema={"type": "object"}, pictures=(photo,)
            )
            with mock.patch.object(agents, "program", lambda agent: [sys.executable, str(fake)]):
                try:
                    return agents.reply(turn), json.loads((data / "prompts").read_text())
                except agents.Failed as e:
                    return str(e), json.loads((data / "prompts").read_text())
                finally:
                    self.forgotten = (data / "forgotten").read_text()

    def test_every_tool_is_refused_and_the_last_reply_counts(self):
        self.assertEqual(self.reply(0), ({"lines": ["kept"]}, [["image", "text"]]))
        self.assertEqual(self.reply(2), ({"lines": ["kept"]}, [["image", "text"], ["text"], ["text"]]))

    def test_no_session_is_left(self):
        for tries in (0, 9):  # one that failed, too
            self.reply(tries)
            self.assertEqual(self.forgotten, "ses_madeUp0123456789")
        with mock.patch.object(agents, "status", lambda agent: {"reason": ""}):
            self.reply(0, "antigravity")
        self.assertEqual(self.forgotten, "conversations clean --yes ses_madeUp0123456789")
        self.assertIn("--no-session-persistence", agents.claude_reply_args("", {}, "", ""))
        started = {}

        def call(rpc, method, **params):
            started[method] = params
            raise agents.Failed

        turn = agents.Turn("codex", Path(), "", None, "", None, schema={"type": "object"})
        with (
            mock.patch.object(agents.Codex, "hello"),
            mock.patch.object(agents.Codex, "call", call),
            self.assertRaises(agents.Failed),
        ):
            agents.Codex(turn).answer()
        self.assertTrue(started["thread/start"]["ephemeral"])

    def test_a_part_of_a_reply_is_not_the_reply(self):
        for said, found in (
            ('Here [1] {you} are: {"lines": ["a"]} Done.', {"lines": ["a"]}),
            ('{"lines": ["a"]}{"lines": []}', {"lines": []}),
            ('[{"lines": ["a"]}, {"lines": ["b"]}]', [{"lines": ["a"]}, {"lines": ["b"]}]),
            ('["preface", {"lines": ["a"]}]', ["preface", {"lines": ["a"]}]),
            ('[1, null, {"lines": ["a"]}]', [1, None, {"lines": ["a"]}]),
            ('See [1]. {"lines": ["a"]}', {"lines": ["a"]}),
            ('{"draft": {"lines": ["a"]}', None),
            ('[{"lines": ["a"]}, {"li', None),
            ("No.", None),
        ):
            turn = agents.Turn("opencode", Path(), "", None, "", None, schema={"type": "object"})
            with (
                self.subTest(said=said),
                mock.patch.object(turn, "run", lambda turn=turn, said=said: turn.on({"text": said})),
            ):
                self.assertEqual(agents.reply(turn), found)

    def test_one_that_never_stops_trying_fails(self):
        said, prompts = self.reply(9)
        self.assertIn("kept trying what was not allowed", said)
        self.assertEqual(len(prompts), 5)


class Ask(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name).resolve()
        fake = self.data / "agent.py"
        fake.write_text(FAKE, encoding="utf-8")
        self.enterContext(mock.patch.object(agents, "program", lambda agent: [sys.executable, str(fake), agent]))
        self.sessions = self.data / "agents" / "projects"  # where the stand-ins keep theirs
        self.enterContext(
            mock.patch.dict(
                os.environ,
                OPENCODE_CONFIG_CONTENT='{"model":"my-choice"}',
                CLAUDE_CONFIG_DIR=str(self.sessions.parent),
            )
        )
        self.restart()

    def restart(self):
        self.lib = server.Library(self.data, self.data / "cache", "http://localhost:8642")
        self.chats = self.lib.ask
        self.headers = {"Origin": self.lib.address, "Content-Type": "application/json"}

    def post(self, action, status=200, **params):
        code, _, body = self.lib.post(ask.PREFIX + action, self.headers, json.dumps(params).encode())
        self.assertEqual(code, status, body)
        return json.loads(body)

    def send(self, agent, text, key=None, **params):
        return self.post("send", c=key, text=text, agent=agent, **params)["c"]

    def wait(self, key, until=lambda c: c.state == "idle"):
        with self.chats.news:
            chat = self.chats.chats[key]
            self.assertTrue(self.chats.news.wait_for(lambda: until(chat), 10), chat.events)
            return chat.events

    def test_exam_marking_keeps_the_conversation_and_does_not_repeat_a_submission(self):
        session = "0f0e0d0c-0b0a-4908-8706-050403020100"
        (self.sessions / "claude").mkdir(parents=True)
        (self.sessions / "claude" / f"{session}.jsonl").touch()

        def mark(turn):
            self.assertIn("out of 3", turn.instructions)
            turn.on({"session": session})
            turn.on({"text": "Here it is. <score>1.5</sc"})
            turn.on({"text": "ore>\n\nShow the units: $\\frac{1}{2}$ m."})
            turn.on({"end": "done"})

        about = [
            {"path": "Mock.md", "problem": {"id": "pressure", "number": 2}, "selection": "Pressure"},
            {"path": ".compendium/photos/test.jpg", "selection": ""},
        ]
        with mock.patch.object(agents.Turn, "run", mark):
            keys = [
                self.send("claude", "12", aside="answer", attempt=f"exam:{n}", marks=3, about=about) for n in range(4)
            ]
            self.assertEqual(len(set(keys)), 4)
            for key in keys:
                events = self.wait(key)
                self.assertEqual(events[0]["about"], about)
                self.assertEqual(events[0]["ask"], "12")
                self.assertEqual(events[-1]["score"], 1.5)
                self.assertEqual([e["text"] for e in events if "text" in e], ["Show the units: $\\frac{1}{2}$ m."])
        self.restart()
        self.assertEqual(keys[0], self.send("claude", "12", aside="answer", attempt="exam:0", marks=3, about=about))
        self.send("claude", "again", keys[0])
        self.assertEqual(self.wait(keys[0])[-1]["end"], "done")
        self.assertTrue(self.chats.chats[keys[0]].summary()["listed"])

    def test_an_invalid_mark_is_an_error_not_a_zero(self):
        for reply in (
            "Yes.",
            "2 of 3. Yes.",
            "<score>2</score>",
            "<score>-1</score>\nYes.",
            "<score>0.25</score>\nYes.",
            "<score>4</score>\nYes.",
            "<score>two</score>\nYes.",
            "<score>1</score>\nYes.\n<score>2</score>\nNo.",
        ):
            with self.subTest(reply=reply), self.assertRaises(ValueError):
                ask.marking(reply, 3)
        self.assertEqual(ask.marking("<score>0</score>\nNo.", 3), (0, "No."))
        key = self.send("claude", "12", aside="answer", attempt="exam:1", marks=3)
        events = self.wait(key)
        self.assertIn("valid mark", events[-1]["error"])
        self.assertFalse(any("score" in e or "text" in e for e in events))

    def test_answer_and_resume_after_restart(self):
        for agent in agents.AGENTS:
            with self.subTest(agent=agent):
                about = [{"path": "Notes.md", "selection": "λ", "mark": 3, "problem": {"number": 1, "id": "sum"}}]
                key = self.send(agent, "Explain this", about=about)
                events = self.wait(key)
                self.assertEqual(events[0]["about"], about)
                self.assertEqual(events[-1].get("end"), "done", events)
                self.assertEqual([e["text"] for e in events if "text" in e], ["café", "!"])
                self.assertEqual(
                    [(e["title"], e["state"]) for e in events if "step" in e],
                    [("Read Notes", "running"), ("Read Notes", "done")],
                )
                if agent in ("claude", "codex"):
                    self.assertIn({"used": 20, "minutes": 300, "resetsAt": 50}, [e.get("limit") for e in events])
                self.restart()
                self.assertEqual(self.chats.summaries()[0]["title"], "Named by " + agent)
                self.send(agent, "again", key)
                more = self.wait(key)[len(events) :]
                self.assertEqual(more[-1].get("end"), "done", more)
                self.assertEqual([e["text"] for e in more if "text" in e], ["café", "!"])
                self.assertEqual(len({e["session"] for e in (*events, *more) if "session" in e}), 1)
                self.assertEqual(self.chats.summaries()[0]["title"], "Named by " + agent)
                self.assertEqual(self.chats.available()["default"], agent)

    def test_a_conversation_without_a_title_goes_by_its_question(self):
        for agent in agents.AGENTS:
            with self.subTest(agent=agent):
                self.assertEqual(self.wait(self.send(agent, "hello"))[-1].get("end"), "done")
                self.assertEqual(self.chats.summaries()[0]["title"], "hello")
        with mock.patch.dict(os.environ, {"no-luna": "1"}):
            self.assertEqual(self.wait(self.send("codex", "Explain this"))[-1].get("end"), "done")
        self.assertEqual(self.chats.summaries()[0]["title"], "Explain this")
        self.wait(self.send("claude", "Explain that", title="Offered"))
        self.assertEqual(self.chats.summaries()[0]["title"], "Offered")
        self.assertFalse(any("named" in e for e in self.wait(self.send("claude", "Explain it", aside="answer"))))

    def test_the_student_allows_what_the_agent_asks_for(self):
        always = {"claude": "git push", "codex": "git push", "opencode": ""}
        for agent, given in {
            "claude": ("allow", "allow always", "deny"),
            "opencode": ("yes", "always", "no"),
            "antigravity": ("yes", None, "no"),
            "codex": (
                '"accept"',
                '{"acceptWithExecpolicyAmendment": {"execpolicy_amendment": ["git", "push"]}}',
                '"decline"',
            ),
        }.items():
            for answer, expected in zip(("once", "always", "no"), given, strict=True):
                with self.subTest(agent=agent, answer=answer):
                    key = self.send(agent, "Push it")
                    self.wait(key, lambda c: any("allow" in e for e in c.events))
                    asks = self.chats.chats[key].asks
                    self.assertEqual(self.chats.summaries()[0]["asks"], agents.AGENTS[agent][0])
                    self.assertEqual(
                        (asks["wants"], asks["what"], asks.get("always")),
                        (agents.AGENTS[agent][0] + " wants to run a command", "git push", always.get(agent)),
                    )
                    self.post("allow", 400, c=key, id=asks["allow"], answer="yes")
                    self.post("allow", 409, c=key, id="another", answer="once")
                    if expected is None:
                        self.post("allow", 409, c=key, id=asks["allow"], answer=answer)
                        self.post("stop", c=key)
                        self.assertEqual(self.wait(key)[-1].get("end"), "stopped")
                        continue
                    self.post("allow", c=key, id=asks["allow"], answer=answer)
                    self.assertEqual(self.wait(key)[-1].get("end"), "done")
                    self.assertEqual((self.data / "answer").read_text(), expected)
                    self.post("allow", 409, c=key, id=asks["allow"], answer=answer)
        self.wait(self.send("claude", "Push it", aside="answer"))  # nobody is there to answer
        self.assertEqual((self.data / "answer").read_text(), "deny")

    def test_the_student_answers_what_the_agent_asks(self):
        left = agents.SKIPPED
        form = {"q1_other": "The resit", "q2": ["0", "1"], "q3_other": left}
        for agent, expected in {
            "claude": {"Which exam?": "The resit", "Which topics?": "Rates, Heat", "How long?": left},
            "opencode": form,
            "antigravity": form,
            "codex": f"Which exam?\nThe resit\n\nWhich topics?\nRates, Heat\n\nHow long?\n{left}",
        }.items():
            with self.subTest(agent=agent):
                key = self.send(agent, "Ask me")
                self.wait(
                    key, lambda c, agent=agent: c.left if agent == "codex" else c.asks and "asked" in c.events[-1]
                )
                if agent == "codex":
                    self.wait(key)
                asked = next(e for e in self.chats.chats[key].events if "asked" in e)
                self.assertEqual(
                    [(q["question"], [o["label"] for o in q["options"]]) for q in asked["questions"]],
                    [
                        ("Which exam?", ["Midterm", "Final"]),
                        ("Which topics?", ["Rates", "Heat"]),
                        ("How long?", ["Short"]),
                    ],
                )
                given = [
                    {"picked": [], "typed": " The resit "},
                    {"picked": [0, 1], "typed": ""},
                    {"picked": [], "typed": ""},
                ]
                self.post("answer", 409, c=key, id="another", answers=given)
                for wrong in (
                    given[:2],
                    [{"picked": [2], "typed": ""}, *given[1:]],
                    [{"picked": 0, "typed": ""}, *given[1:]],
                    [{}, *given[1:]],
                ):
                    self.post("answer", 400, c=key, id=asked["asked"], answers=wrong)
                self.post("answer", c=key, id=asked["asked"], answers=given)
                events = self.wait(key)
                self.assertEqual(events[-1].get("end"), "done", events)
                self.assertEqual(
                    [[a["answer"] for a in e["answers"]] for e in events if "answers" in e],
                    [["The resit", "Rates, Heat", ""]],
                )
                answer = (self.data / "answer").read_text()
                self.assertEqual(answer if agent == "codex" else json.loads(answer), expected)
                self.post("answer", 409, c=key, id=asked["asked"], answers=given)
                self.assertIn("The resit", ask.history(events))
        self.assertFalse(
            self.chats.ask(
                self.chats.chats[self.send("claude", "Check it", aside="answer")], "", "claude", None, "", ""
            ).questions
        )

    def test_an_answer_may_be_about_a_file(self):
        key = self.send("claude", "Ask me")
        self.wait(key, lambda c: c.asks and "asked" in c.events[-1])
        answers = [{"picked": [1], "typed": ""}, {"picked": [], "typed": "Rates"}, {"picked": [], "typed": ""}]
        self.post(
            "answer", c=key, id=self.chats.chats[key].asks["asked"], answers=answers, about=[{"path": "Notes.md"}]
        )
        events = self.wait(key)
        self.assertEqual([[a["path"] for a in e["about"]] for e in events if "answers" in e], [["Notes.md"]])
        told = json.loads((self.data / "answer").read_text())
        self.assertIn("Notes.md", told["Which topics?"])
        self.assertNotIn("Notes.md", told["Which exam?"])

    def test_what_a_request_lacks_is_refused(self):
        ask = {"text": "hello", "agent": "claude"}
        for sent in (
            {"text": 1},
            {"c": 1},
            {"text": " "},
            {"agent": "none"},
            {"title": 1},
            {"aside": "other"},
            {"aside": "notes"},
            {"from": {"c": 1, "item": "x"}},
            {"edit": "1"},
            {"edit": True},
            {"aside": "answer", "attempt": "", "marks": 2},
            {"aside": "answer", "attempt": "a", "marks": 0},
            {"attempt": "a", "marks": 2},
            {"c": "x", "aside": "answer", "attempt": "a", "marks": 2},
            {"about": [{"path": "../x"}]},
        ):
            with self.subTest(sent):
                self.post("send", 400, **ask | sent)
        self.post("send", 400, text="hello")
        self.post("allow", 400, c="x", id="1", answer="maybe")
        self.post("allow", 400, c="x", id=1, answer="once")
        self.post("answer", 400, c="x", id=1, answers=[])
        self.post("other", 404)
        self.post("folder", 400)
        for action, more in (
            ("send", ask),
            ("stop", {}),
            ("cancel", {}),
            ("delete", {}),
            ("resume", {}),
            ("allow", {"id": "1", "answer": "once"}),
            ("answer", {"id": "1", "answers": []}),
        ):
            self.post(action, 404, c="gone", **more)
        self.assertEqual(self.chats.chats, {})

    def test_a_conversation_keeps_its_agent(self):
        key = self.send("claude", "hello")
        self.wait(key)
        self.post("send", 409, c=key, text="hello", agent="codex")
        self.post("send", 409, c=key, text="hello", agent="claude", edit=99)
        self.post("resume", 409, c=key)

    def test_what_the_agent_wants_is_told_in_words(self):
        folder, home = self.data, Path.home()
        self.assertEqual(
            agents.wanted("read", {"file_path": str(folder / "Notes.md")}, folder), ("read a file", "Notes.md")
        )
        self.assertEqual(
            agents.wanted("edit", {}, folder, str(home / "x/y.md")),
            ("change files outside your compendium", "~/x/y.md"),
        )
        self.assertEqual(agents.wanted("webfetch", {"url": "x"}, folder), ("use webfetch", '{"url": "x"}'))

    def test_a_scratch_directory_lasts_while_the_agent_answers(self):
        key = self.send("claude", "Please wait")
        scratch = self.data / ".compendium/scratch" / key
        self.assertTrue(scratch.is_dir())
        self.assertIn(f".compendium/scratch/{key},", self.chats.chats[key].turn.instructions)
        self.post("stop", c=key)
        self.wait(key)
        self.assertFalse(scratch.exists())

    def test_at_the_same_time_and_stop(self):
        first = self.send("claude", "wait")
        self.wait(first, lambda c: any("text" in e for e in c.events))
        self.post("send", 409, c=first, agent="claude", text="now")
        self.post("delete", 409, c=first)
        second = self.send("opencode", "wait")
        self.wait(second, lambda c: any("text" in e for e in c.events))  # with the first still at work
        third = self.send("codex", "next")
        self.assertEqual(self.wait(third)[-1]["end"], "done")
        self.assertEqual([c["state"] for c in self.chats.summaries()], ["idle", "running", "running"])
        self.post("stop", c=second)
        self.assertEqual(self.wait(second)[-1]["end"], "stopped")
        self.assertEqual(self.chats.chats[first].state, "running")
        self.post("stop", c=first)
        self.assertEqual(self.wait(first)[-1]["end"], "stopped")
        self.assertEqual(self.chats.turns, 0)
        self.post("delete", c=third)
        self.restart()
        self.assertNotIn(third, self.chats.chats)
        self.post("stop", 404, c=third)

    def job(self, kind, text="hello", agent="claude", path="Inbox", **more):
        return self.send(agent, text, aside=kind, about=[{"path": path}], title=path.rsplit("/", 1)[-1], **more)

    def settled(self):
        with self.chats.news:
            self.assertTrue(self.chats.news.wait_for(lambda: not self.chats.busy(), 10), self.chats.summaries())

    def states(self):
        return [(c.job, c.state) for c in self.chats.jobs("queued", "running", "waiting")]

    def test_one_job_at_a_time_and_the_others_after_it(self):
        inbox, course = self.data / "Inbox", "Terms/01. Fall 2030/Chemistry"
        inbox.mkdir()
        for name in ("a.pdf", "b.pdf"):
            (inbox / name).write_bytes(b"x")
        self.send("codex", "hello")
        first = self.job("notes", "wait", path=course)
        everything = self.job("inbox")
        self.assertEqual(self.job("inbox"), everything)  # asked for twice, it is done once
        one, gone = self.job("inbox", path="Inbox/a.pdf"), self.job("inbox", path="Inbox/b.pdf")
        self.assertEqual(self.job("notes", "wait", path=course), first)
        degree = self.job("degree", agent="opencode", path="Degree.yaml")
        self.assertEqual(
            self.states(),
            [("notes", "running"), ("inbox", "queued"), ("inbox", "queued"), ("inbox", "queued"), ("degree", "queued")],
        )
        self.assertEqual(self.chats.transcribing(course).path.stem, first)
        self.assertIsNone(self.chats.transcribing("Terms/01. Fall 2030/Physics"))
        self.assertIsNone(self.chats.processing())
        shown = {c["id"]: c["job"] for c in self.chats.summaries()}
        self.assertEqual([shown[k]["name"] for k in (first, one, degree)], ["Chemistry", "Inbox", "Degree and grades"])
        self.post("send", 409, c=one, text="Go", agent="claude")
        self.post("stop", c=one)
        self.assertNotIn(one, self.chats.chats)
        turn = self.chats.chats[first].turn
        self.assertIn(ask.PROGRESS, turn.instructions)
        self.assertTrue(turn.subagents)
        (inbox / "b.pdf").unlink()
        self.post("stop", c=first)  # it alone, and the next begins
        self.settled()
        self.assertNotIn(gone, self.chats.chats)  # nothing of it is left to process
        self.assertEqual([c.summary()["done"] for c in self.chats.jobs()], [False, True, True])
        began = [self.chats.chats[k].began for k in (first, everything, degree)]
        self.assertEqual(began, sorted(began))
        self.assertGreater(began[1], self.chats.chats[everything].events[0]["at"])
        self.assertEqual(self.chats.chats[degree].events[0]["agent"], "opencode")
        self.assertEqual(self.chats.available()["default"], "codex")  # Ask keeps its own agent

    def test_jobs_go_on_after_a_restart(self):
        course = self.data / "Terms/01. Fall 2030/Chemistry"
        first = self.job("coursework", "wait")
        second = self.job("degree")
        for name in (
            "Materials/Originals/Slides/1.pdf",
            "Class Notes/Originals/2030-09-01.pdf",
            "Class Notes/Transcribed/2030-09-01.md",
            "Work/Essay/essay.docx",
        ):
            (course / name).parent.mkdir(parents=True, exist_ok=True)
            (course / name).write_bytes(b"x")
        old, turn = self.chats, self.chats.chats[first].turn
        self.restart()
        end = self.chats.chats[first].events[-1]
        self.assertIn("closed before the job finished", end["error"])
        self.assertEqual([Path(f).name for f in end["copied"]], ["2030-09-01.pdf", "1.pdf", "essay.docx"])
        self.assertEqual(self.states(), [("degree", "queued")])
        self.assertTrue(self.chats.busy())
        self.chats.advance(self.lib.renderer)
        self.assertEqual(self.wait(second)[-1]["end"], "done")
        with mock.patch.object(old, "advance"):
            turn.stop()
            with old.news:
                old.news.wait_for(lambda: not old.turns, 10)

    def test_a_used_up_limit_pauses_the_jobs(self):
        resets = int(time.time()) + 600
        limit: dict[str, str | int] = {"error": "Used up."}
        answer = self.chats.answer

        def used_up(chat, renderer):
            answer(chat, renderer)
            self.chats.record(chat, {"text": "Half of it."})
            self.chats.record(chat, limit)

        with mock.patch.object(self.chats, "answer", used_up):
            failed = self.job("degree")
            self.settled()  # nobody knows when that limit resets
            limit["resetsAt"] = resets
            first = self.job("coursework")
            self.wait(first, lambda c: c.state == "waiting")
        second = self.job("degree", "More grades")
        self.assertEqual(self.states(), [("coursework", "waiting"), ("degree", "queued")])
        self.chats.resume(self.lib.renderer)
        self.chats.advance(self.lib.renderer)
        self.assertEqual(self.chats.turns, 0)
        with mock.patch.object(ask.time, "time", return_value=resets + 60):
            self.chats.resume(self.lib.renderer)
            self.settled()
        chat = self.chats.chats[first]
        self.assertTrue(chat.job and not chat.summary()["listed"])
        self.assertIn("Continue", [e.get("ask") for e in chat.events])
        self.assertNotIn("Half", ask.closing(chat.events))
        self.assertTrue(ask.closing(chat.events))
        self.assertEqual([self.chats.chats[k].summary()["done"] for k in (failed, first, second)], [False, True, True])
        with mock.patch.object(self.chats, "answer", used_up):
            limit["resetsAt"] = resets + 900
            third = self.job("degree", "And more")
            self.wait(third, lambda c: c.state == "waiting")
        self.post("stop", c=third)
        self.assertEqual((self.states(), self.chats.chats[third].events[-1]["end"]), ([], "stopped"))
        self.assertEqual({c.path.stem for c in self.chats.ended("degree")}, {failed, second, third})

    def test_a_job_may_read_the_folders_it_is_told_of(self):
        home = self.data / "home"
        (home / "Uni work, 2029").mkdir(parents=True)
        (home / "Downloads").mkdir()
        with mock.patch.object(ask.Path, "home", return_value=home):
            for text, found in (
                ("It is in Uni work, 2029.", ["Uni work, 2029"]),
                (f'Look in "{home / "Downloads"}", and Uni work, 2029', ["Downloads", "Uni work, 2029"]),
                ("All over my computer", []),
                (f"In {home} or {self.data}", []),
            ):
                self.assertEqual([f.name for f in ask.folders(text)], found)
            key = self.job("coursework", "wait in Downloads")
            turn = self.chats.chats[key].turn
        folder = (home / "Downloads").as_posix()
        self.assertEqual((turn.reads, turn.web), ((home / "Downloads",), False))
        self.assertIn(ask.NO_WEB, turn.instructions)
        args = agents.claude_args("", None, reads=turn.reads, web=True)
        denied = args.index("--disallowedTools")
        self.assertLess(args.index(f"Read(/{folder}/**)"), denied)
        self.assertGreater(args.index(f"Edit(/{folder}/**)"), denied)
        self.assertIn("WebFetch", args[:denied])
        rules = json.loads(agents.opencode_env(reads=turn.reads, web=True)["OPENCODE_CONFIG_CONTENT"])["permissions"]
        for action, effect in (("external_directory", "allow"), ("edit", "deny")):
            self.assertIn({"action": action, "resource": f"{folder}/*", "effect": effect}, rules)
        self.assertIn({"action": "webfetch", "resource": "*", "effect": "allow"}, rules)
        self.post("stop", c=key)
        self.settled()
        turn = self.chats.ask(self.chats.chats[self.job("degree")], "", "claude", None, "", "")
        self.assertTrue(turn.web)
        self.assertNotIn(ask.NO_WEB, turn.instructions)
        self.settled()

    def test_a_quiz_the_library_cannot_show_goes_back_to_the_agent(self):
        engine()  # V8 crashes on exit when the thread that first loaded it is gone
        for needed, fixes, broken in ((1, 1, False), (9, ask.FIXES, True)):
            events = self.wait(self.send("claude", f"Make a quiz mended at fix {needed}"))
            name = "Terms/01. Fall 2030/Chemistry/Practice/2030-10-02 Rates.yaml"
            self.assertEqual([e["fix"] for e in events if "fix" in e], [[name]] * fixes, events)
            link = (
                "\n\nSaved as [2030-10-02 Rates](Terms/01.%20Fall%202030/Chemistry/Practice/2030-10-02%20Rates.yaml)."
            )
            self.assertEqual([e["text"] for e in events if "text" in e], ["café", "!"] + [link] * (not broken))
            self.assertEqual((events[-1]["end"], events[-1].get("broken")), ("done", [name] if broken else None))
        events = self.wait(self.send("claude", "Put a quiz elsewhere"))
        self.assertFalse(any("fix" in e for e in events))
        links = "".join(e.get("text", "") for e in events)
        for name in (f"{datetime.date.today()}%20Heat", "2030-10-03%20Light"):
            self.assertIn(f"Practice/{name}.yaml)", links)
        self.assertNotIn("broken", events[-1])
        self.assertFalse(any("fix" in e for e in self.wait(self.send("claude", "Explain this"))))

    def test_a_diagram_that_cannot_be_drawn_goes_back_to_the_agent(self):
        engine()
        for needed, fixes in ((1, 1), (2, 2), (9, ask.FIXES)):
            key = self.send("claude", f"Draw it right at fix {needed}")
            events = self.wait(key)
            self.assertEqual([e["diagrams"] for e in events if "fix" in e], [2] * fixes, events)
            self.assertEqual(events[-1]["end"], "done")
            self.assertNotIn("broken", events[-1])
            self.assertNotIn("Here", "".join(e.get("text", "") for e in events))
            answer = self.chats.chats[key].answers()[-1]
            shown = self.post("render", text=answer)["html"]
            if needed > fixes:
                self.assertEqual(shown.count(ask.UNDRAWN), 2)
                self.assertNotIn("Error", shown)
                continue
            right = (
                "Look:\n\n- ```dot Heap\n  digraph { one }\n  ```\n\nand\n\n"
                "```dot\ndigraph { ok }\n```\n\n```dot\ndigraph { two }\n```\n\nDone."
            )
            self.assertEqual(answer.strip(), right)
            self.assertEqual(ask.closing(events), right)
            self.assertIn(right, ask.history(events))
            self.assertNotIn("diagram-error", shown)

    def test_a_corrected_diagram_takes_the_place_of_the_old_only_in_its_answer(self):
        bad, good = "```dot\nbad\n```", "```dot\ndigraph { a }\n```"
        events = [
            {"ask": bad, "about": []},
            {"text": bad},
            {"ask": f"Again: {bad}", "about": []},
            {"text": f"First {bad}\n\n"},
            {"answered": "q", "answers": [{"question": "Which?", "answer": bad}], "about": []},
            {"text": bad},
            {"text": f"\n\n{bad}"},
            {"redrawn": [[bad, good]]},
            {"text": "."},
        ]
        told = ask.history(events)
        self.assertEqual((told.count(bad), told.count(good)), (4, 3))
        self.assertIn(f"You\nFirst {good}", told)
        self.assertIn(f"You\n{good}\n\n{good}.", told)

    def test_a_fix_of_a_diagram_asks_the_student_for_nothing(self):
        engine()
        turns = []

        def run(turn):
            turns.append(turn)
            turn.on({"session": "s"})
            if len(turns) == 1:
                # A short remark with a diagram goes among the steps; a tool may run in the middle of one.
                turn.on({"text": "Look. " * 50 + "\n\n```dot\nremark\n```"})
                turn.on({"step": "1", "title": "Read", "state": "running"})
                turn.on({"text": "Look. " * 80 + "\n\n```dot\nbad\n"})
                turn.on({"step": "2", "title": "Read", "state": "running"})
                turn.on({"text": "```\n\nand\n\n```dot\nbad\n```"})
            else:
                turn.on({"text": "```dot\ndigraph { a }\n```"})
            turn.on({"end": "done"})

        with mock.patch.object(agents.Turn, "run", run):
            key = self.send("claude", "Draw")
            events = self.wait(key)
        self.assertEqual([e["diagrams"] for e in events if "fix" in e], [1])
        self.assertNotIn("remark", turns[1].text)
        self.assertEqual([(t.attended, t.questions) for t in turns], [(True, True), (False, False)])
        answer = self.chats.chats[key].answers()[-1]
        self.assertNotIn("bad", answer)
        self.assertEqual(answer.count("digraph { a }"), 2)

    def test_a_file_of_the_student_is_left_where_it_is(self):
        """Files that appear or change during an answer are the agent's when it reports writing them or gives their
        link alone, whether or not other conversations go on."""
        for agent in agents.AGENTS:
            with self.subTest(agent=agent):
                shutil.rmtree(self.data / "Terms", ignore_errors=True)
                course = self.data / "Terms/01. Fall 2030/Chemistry"
                (course / "Practice").mkdir(parents=True)
                (course / "Practice/2030-10-01 Old.yaml").write_text("version: 1", encoding="utf-8")
                events = self.wait(self.send(agent, "Beside the student"))
                today = datetime.date.today()
                self.assertCountEqual(
                    [f.relative_to(course).as_posix() for f in course.glob("**/*.*")],
                    [
                        "Practice/2030-10-01 Old.yaml",
                        "Practice/2030-10-04 Theirs.yaml",
                        f"Practice/{today} Mine.md",
                        f"Practice/{today} Shell.md",
                        "Theirs.md",
                    ],
                    events,
                )
                self.assertFalse(any("fix" in e for e in events), events)
                self.assertNotIn("broken", events[-1])
                self.assertIn(f"Practice/{today}%20Mine.md)", events[-2]["text"] + events[-3]["text"])

    def test_the_files_an_answer_hands_over(self):
        for said, names in (
            ("Done.\n\n[Quiz](Quiz%201.yaml)", ["Quiz 1.yaml"]),
            ("[A](a.md)\n[B](b.md)", ["a.md", "b.md"]),
            (f"[**A**](<{self.data.as_posix()}/a.md>)", ["a.md"]),
            ("I read [A](a.md).\n\n- [B](b.md)\n\n> [C](c.md)", []),
            ("[A](https://example.com/a.md)\n\n[B](http://[)\n\n`a.md`", []),
        ):
            with self.subTest(said=said):
                self.assertEqual(ask.given(self.data, said), {self.data / name for name in names})
        # Some systems resolve a name that no file can have, and others raise an error.
        self.assertFalse([f for f in ask.given(self.data, "[A](%00.md)") if f.name != "\0.md"])

    def test_an_edited_question_replaces_what_came_after(self):
        key = self.send("claude", "First")
        self.wait(key)
        second = len(self.wait(key))
        self.send("claude", "Second", key)
        self.wait(key)
        with mock.patch.object(self.chats, "ask", side_effect=self.chats.ask) as asked:
            self.post("send", c=key, text="Better", agent="claude", edit=second)
            self.wait(key)
            _, text, _, session = asked.call_args_list[0].args[:4]
            self.assertIsNone(session)
            self.assertTrue(
                "First" in text and "café!" in text and text.endswith("Better") and "Second" not in text, text
            )
            self.post("send", 409, c=key, text="Again", agent="claude", edit=second)
            self.post("send", c=key, text="Start over", agent="claude", edit=0)
            self.wait(key)
            self.assertEqual(asked.call_args_list[1].args[1], "Start over")
        self.restart()
        self.assertEqual(self.chats.summaries()[0]["title"], "Start over")
        self.assertEqual([e["ask"] for e in self.chats.chats[key].standing().values() if "ask" in e], ["Start over"])

    def test_a_file_is_sent_once_in_a_session(self):
        notes = self.data / "Notes.md"
        notes.write_text("## Heat\n\nIt flows.", encoding="utf-8")
        with mock.patch.object(self.chats, "ask", side_effect=self.chats.ask) as asked:

            def sent(text, key=None, **params):
                about = [{"path": "Notes.md", "selection": text}]
                key = self.send("claude", text, key, about=about, **params)
                self.wait(key)
                return key, "It flows." in asked.call_args.args[1]

            key, first = sent("First")
            self.assertTrue(first)
            self.assertFalse(sent("Second", key)[1])
            notes.write_text("## Heat\n\nIt flows. Always.", encoding="utf-8")
            self.assertTrue(sent("Third", key)[1])
            self.assertFalse(sent("Fourth", key)[1])
            self.assertTrue(sent("Other", key, edit=0)[1])  # in a new session
            self.assertTrue(sent("Elsewhere")[1])
            about = [{"path": "Notes.md"}]
            key = self.send("opencode", "Hi", about=about, model="gone")  # which fails before the agent is asked
            self.assertIn("error", self.wait(key)[-1])
            self.wait(self.send("opencode", "Hi", key, about=about))
            self.assertIn("It flows.", asked.call_args.args[1])

    def saved(self, agent):
        return {f.stem for f in (self.sessions / agent).glob("*.jsonl")}

    def test_a_conversation_is_deleted_from_its_agent_too(self):
        for agent in agents.AGENTS:
            with self.subTest(agent=agent):
                other = self.send(agent, "Mine")
                self.wait(other)
                before = self.saved(agent)
                key = self.send(agent, "First")
                self.wait(key)
                self.send(agent, "Better", key, edit=0)  # which leaves the first session behind
                self.wait(key)
                made = self.saved(agent) - before
                self.assertEqual(len(made), 2)
                for session in made:
                    (self.sessions / agent / session / "subagents").mkdir(parents=True)
                self.assertEqual(self.post("delete", c=key), {})
                self.assertEqual(self.saved(agent), before)
                if agent == "claude":
                    self.assertFalse([f for f in (self.sessions / agent).iterdir() if f.is_dir()])
                self.assertFalse((self.chats.folder / f"{key}.jsonl").exists())
                self.assertIn(other, self.chats.chats)

    def test_what_an_agent_cannot_delete_is_told(self):
        for agent, (name, _, _) in agents.AGENTS.items():
            with self.subTest(agent=agent), mock.patch.dict(os.environ, stuck="yes"):
                key = self.send(agent, "First")
                self.wait(key)
                for session in self.saved(agent):
                    (self.sessions / agent / session).mkdir()
                with mock.patch.object(agents.shutil, "rmtree", side_effect=PermissionError):
                    self.assertEqual(self.post("delete", c=key), {"left": name})
                self.assertNotIn(key, self.chats.chats)
        with mock.patch.object(agents, "program", side_effect=AssertionError):  # nothing is run or removed
            for agent in agents.AGENTS:
                for session in ("", "*", "../x", "memory", "--all", "0f0e0d0c-0b0a-4908-8706-050403020100/.."):
                    self.assertFalse(agents.forget(agent, session, self.data))

    def test_a_conversation_goes_on_when_the_agent_has_lost_its_session(self):
        (self.data / "Notes.md").write_text("It flows.", encoding="utf-8")
        about, turns, begin = [{"path": "Notes.md"}], [], self.chats.ask

        def begun(*args):
            turns.append(begin(*args))
            return turns[-1]

        for agent in agents.AGENTS:
            with self.subTest(agent=agent):
                key = self.send(agent, "What is heat?", about=about)
                self.wait(key)
                lost = self.chats.chats[key].session
                (self.sessions / agent / f"{lost}.jsonl").unlink()
                with mock.patch.object(self.chats, "ask", begun):
                    self.send(agent, "And cold?", key, about=about)
                    events = self.wait(key)
                self.assertEqual(events[-1].get("end"), "done", events)
                self.assertFalse(any("error" in e for e in events))
                text = turns[-1].text
                self.assertTrue("It flows." in text and "What is heat?" in text and "café!" in text, text)
                self.assertTrue(text.endswith("And cold?"), text)
                self.assertNotEqual(self.chats.chats[key].session, lost)
                self.send(agent, "again", key, about=about)  # in the new session
                self.assertEqual(self.wait(key)[-1].get("end"), "done")

    def test_a_new_session_is_told_the_latest_part_of_a_long_conversation(self):
        events = [{"ask": "First", "about": []}, {"text": "long " * ask.HISTORY}, {"ask": "Last", "about": []}]
        told = ask.history(events)
        self.assertTrue(told.startswith("The conversation so far, without its beginning"), told[:99])
        self.assertTrue("Last" in told and "First" not in told and len(told) < ask.HISTORY + 200)

    def test_a_check_ends_when_the_page_no_longer_needs_it(self):
        check = self.send("codex", "Check my answer", aside="answer")
        self.wait(check)
        self.post("end", c=check)
        self.assertNotIn(check, self.chats.chats)
        self.assertFalse(self.saved("codex"))
        self.post("end", 404, c=check)
        running = self.send("claude", "Check it, wait", aside="answer")
        self.wait(running, lambda c: c.session)
        self.post("end", c=running)  # it is stopped first
        with self.chats.news:
            self.assertTrue(self.chats.news.wait_for(lambda: running not in self.chats.chats, 10))
        for _ in range(100):
            if not self.saved("claude"):
                break
            time.sleep(0.05)
        self.assertFalse(self.saved("claude"))
        running = self.send("claude", "Check it, wait", aside="answer")
        self.wait(running, lambda c: c.session)
        with self.chats.news:  # another tab continues it in Ask while it stops
            self.post("end", c=running)
            self.post("reopen", c=running, keep=True)
        self.wait(running)
        self.assertFalse(self.chats.chats[running].ending)
        self.post("delete", c=running)
        asked, went_on, kept = (self.send("claude", "hello", aside=a) for a in (None, "answer", "answer"))
        for key in (asked, went_on, kept):
            self.wait(key)
        self.wait(self.send("claude", "Why?", went_on))
        self.assertEqual(self.post("reopen", c=kept, keep=True), {"c": kept})
        for key in (asked, went_on, kept):
            self.post("end", c=key)
            self.assertIn(key, self.chats.chats)
        self.assertEqual(len(self.saved("claude")), 3)

    def test_a_check_ends_once_it_has_gone_unused_for_long(self):
        exam = {"attempt": "exam:1", "marks": 3}
        asides = ({}, {"aside": "answer"}, {"aside": "answer"}, {"aside": "answer"} | exam, {"aside": "coursework"})
        asked, check, kept, marked, job = (self.send("claude", "hello", **a) for a in asides)
        for key in (asked, check, kept, marked, job):
            self.wait(key)
        self.post("reopen", c=kept, keep=True)
        self.restart()

        def after(days):
            with mock.patch.object(ask.time, "time", return_value=time.time() + days * ask.DAY):
                for _ in range(5):
                    self.chats.end_unused()
            return set(self.chats.chats)

        self.assertEqual(after(6), {asked, check, kept, marked, job})
        self.assertEqual(after(8), {asked, kept, marked, job})
        self.assertEqual(after(31), {asked, kept, job})
        self.assertEqual(after(9999), {asked, kept, job})
        self.assertEqual(self.saved("claude"), {self.chats.chats[key].session for key in (asked, kept, job)})

    def test_a_check_that_has_ended_goes_on_from_what_the_page_has(self):
        params = {"text": "Check my answer.\n\n12", "said": "Show the units.", "agent": "claude", "aside": "answer"}
        self.post("reopen", 400, c="0" * 32, **params | {"said": None})
        check = self.post("reopen", c="0" * 32, **params)["c"]
        self.assertFalse(self.chats.chats[check].summary()["listed"])
        kept = self.post("reopen", c="0" * 32, keep=True, **params)["c"]
        self.restart()
        self.assertTrue(self.chats.chats[kept].summary()["listed"])
        self.assertFalse(any("error" in e for e in self.chats.chats[kept].events))
        with mock.patch.object(self.chats, "ask", side_effect=self.chats.ask) as asked:
            self.send("claude", "Why?", kept)
            self.assertEqual(self.wait(kept)[-1]["end"], "done")
        text = asked.call_args.args[1]
        self.assertTrue("12" in text and "Show the units." in text and text.endswith("Why?"), text)

    def test_an_answer_offers_conversations(self):
        course = "Terms/01. Fall 2030/Chemistry, Part 1 [A]"
        (self.data / course).mkdir(parents=True)
        fence = f'Two.\n\n```chats\n- course: {course}\n  title: Theory guide\n  prompt: |\n    Say "why", id=1 & <b>.\n- course: ../Away\n  title: On\n  prompt: 2030-01-02\n```\n\nAfter'
        out = ask.render(self.lib.renderer, fence)
        items = json.loads(html.unescape(re.search('<div class="ask-chats" data-chats="(.*?)"></div>', out)[1]))
        self.assertEqual(
            items,
            [
                {
                    "path": course,
                    "course": "Chemistry, Part 1",
                    "title": "Theory guide",
                    "prompt": 'Say "why", id=1 & <b>.',
                },
                {"path": "", "course": "Away", "title": "On", "prompt": "2030-01-02"},
            ],
        )
        self.assertTrue("Two." in out and "After" in out and "compendium-chats" not in out, out)
        self.assertNotIn("ask-chats", ask.render(self.lib.renderer, "```chats\nnot a list\n```"))
        first = self.send("claude", "Material for my finals")
        self.wait(first)
        second = self.send("claude", "Go", title="Chemistry: Theory guide", **{"from": {"c": first, "item": "0-0"}})
        self.wait(second)
        self.restart()
        told = {c["id"]: (c["title"], c["from"], c["done"]) for c in self.chats.summaries()}
        self.assertEqual(
            told,
            {
                first: ("Material for my finals", None, True),
                second: ("Chemistry: Theory guide", {"c": first, "item": "0-0"}, True),
            },
        )
        self.post("send", 400, c=None, text="Go", agent="claude", **{"from": "x"})

    def test_an_aside_joins_the_conversations_once_the_student_goes_on(self):
        key = self.send("claude", "Check my answer", aside="answer")
        self.wait(key)
        self.wait(self.send("claude", "Check it again", key, aside="answer"))
        self.restart()
        self.assertFalse(self.chats.summaries()[0]["listed"])
        self.wait(self.send("claude", "Why?", key))
        self.assertTrue(self.chats.summaries()[0]["listed"])
        self.post("send", 400, c=None, text="Go", agent="claude", aside="yes")

    def test_interrupted_turn_and_truncated_last_line(self):
        key = self.send("codex", "hello")
        self.wait(key)
        path = self.chats.folder / f"{key}.jsonl"
        path.write_bytes(path.read_bytes().rsplit(b"\n", 2)[0] + b'\n{"text":"')
        self.restart()
        self.assertIn("interrupted", self.wait(key)[-1]["error"])
        self.send("codex", "again", key)
        self.assertEqual(self.wait(key)[-1]["end"], "done")
        self.restart()
        self.assertEqual(sum("error" in e for e in self.wait(key)), 1)

    def test_unexpected_exit_and_sign_in(self):
        for agent in ("claude", "opencode", "codex"):
            self.assertIn("unexpectedly", self.wait(self.send(agent, "crash"))[-1]["error"])
        with mock.patch.dict(os.environ, {"signed-out": "yes", "acp-login": "yes"}):
            self.assertIn("codex login", agents.status("codex")["reason"])
            self.assertIn("claude auth login", self.wait(self.send("claude", "hello"))[-1]["error"])
            self.assertIn("opencode auth login", self.wait(self.send("opencode", "hello"))[-1]["error"])
        with mock.patch.object(agents, "program", side_effect=FileNotFoundError):
            self.assertFalse(agents.status("claude")["installed"])
            self.assertIsNone(self.chats.available()["default"])

    def test_a_sign_in_is_checked_again(self):
        said = [{"reason": agents.sign_in("claude")}, {"reason": ""}]
        with mock.patch.object(agents, "status", lambda agent: said.pop(0)), mock.patch.object(agents.time, "sleep"):
            self.assertEqual(self.wait(self.send("claude", "hello"))[-1]["end"], "done")

    def test_page_checks(self):
        for action in ("send", "stop", "delete", "render"):
            for headers in (
                {},
                {"Origin": "http://localhost:1234"},
                {"Origin": "https://example.org"},
                {"Content-Type": "text/plain"},
            ):
                code, _, body = self.lib.post(ask.PREFIX + action, self.headers | headers if headers else {}, b"{}")
                self.assertEqual(code, 403)
                self.assertIn("error", json.loads(body))
        self.post("send", 400, agent="claude", text="hi", about=[{"path": "../Notes.md"}])
        self.post("send", 400, agent="unknown", text="hi")
        self.assertFalse(self.chats.folder.exists())

    def test_availability_checks_run_together(self):
        ready = threading.Barrier(len(agents.AGENTS))

        def check(agent):
            ready.wait(timeout=5)
            return {"id": agent, "usable": agent == "codex"}

        with mock.patch.object(agents, "status", check):
            status, _, body = self.lib.route(ask.PREFIX + "agents", "")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["default"], "codex")

    def test_compendium_commands_come_from_the_command_line(self):
        with mock.patch.dict(agents.COMMANDS, {"inbox": {}}):
            self.assertTrue(agents.allowed_command('compendium inbox done "Inbox/Lecture 1.pdf"', self.data))
            self.assertTrue(
                agents.allowed_command(
                    "/bin/bash -lc 'compendium inbox done \"Inbox/Lecture 1.pdf\"'", self.data, wrapped=True
                )
            )
            self.assertIn("Bash(compendium inbox *)", agents.claude_args("", None))
            self.assertNotIn("Agent", " ".join(agents.claude_args("", None)))
            self.assertIn("Read,Glob,Grep,Edit,Write,Bash,Skill,Agent", agents.claude_args("", None, subagents=True))
            rules = json.loads(agents.opencode_env()["OPENCODE_CONFIG_CONTENT"])["permissions"]
            self.assertIn({"action": "shell", "resource": "compendium inbox *", "effect": "allow"}, rules)
            self.assertEqual(rules[-1]["effect"], "deny")
            for command in ("setup", "upgrade", "uninstall", "inbox done ../x", "new && echo x"):
                self.assertFalse(agents.allowed_command(f"compendium {command}", self.data))

    def test_the_student_chooses_among_the_models_the_agent_lists(self):
        for agent, (small, big, current, group) in {
            "claude": ("small", "big", "big", "More"),
            "codex": ("small", "big", "small", ""),
            "opencode": ("p/small", "p/big", "p/small", "P"),
            "antigravity": ("p/small", "p/big", "p/small", "P"),
        }.items():
            with self.subTest(agent=agent):
                found = json.loads(self.lib.route(ask.PREFIX + "models", "agent=" + agent)[2])
                self.assertEqual(found["current"], current)
                self.assertEqual([m["id"] for m in found["models"]], [small, big])
                efforts = [] if agent == "opencode" else ["low", "high"]
                self.assertEqual(
                    found["models"][1],
                    {
                        "id": big,
                        "name": "Big",
                        "about": "",
                        "group": group,
                        "efforts": efforts,
                        "effort": "high" if efforts else "",
                    },
                )
                key = self.send(
                    agent, "Explain this with big", model=big, effort="low" if agent == "antigravity" else "high"
                )
                self.assertNotIn("error", self.wait(key)[-1])
                self.assertEqual(self.chats.summaries()[0]["model"], big)
                self.assertEqual(self.saved(agent), {self.chats.chats[key].session})  # none is left by listing them
        self.assertIn("no longer offers", self.wait(self.send("opencode", "Hi", model="gone"))[-1]["error"])
        self.post("send", 400, text="Hi", agent="claude", model="--settings")
        self.post("send", 400, text="Hi", agent="claude", effort="ultra")
        self.assertEqual(self.lib.route(ask.PREFIX + "models", "agent=other")[0], 404)

    def test_a_command_may_hold_any_text_in_quotes(self):
        folder = Path.cwd()
        for command in (
            'compendium inbox done "Inbox/new (2).pdf" Terms/x.pdf',
            "compendium inbox left 'a & b.pdf' \"Which course is it for?\"",
        ):
            self.assertTrue(agents.allowed_command(command, folder), command)
        for command in (
            'compendium inbox left x "$(ls)"',
            "compendium new 'a' | sh",
            'compendium inbox left x "`ls`"',
            "compendium inbox left x (y)",
            'compendium inbox left "a\nb" c',
        ):
            self.assertFalse(agents.allowed_command(command, folder), command)

    def test_a_used_up_limit_says_when_it_resets(self):
        turn = agents.Turn("claude", self.data, "", None, "", lambda event: None)
        turn.limit(84, 10080, 4)
        self.assertRaisesRegex(
            agents.Failed, "usage limit. Try again later", turn.failed, "You've hit your session limit"
        )
        turn.limit(100, 300, int(time.time()) + 600)
        with self.assertRaisesRegex(agents.Failed, r"usage limit. It resets at \d\d:\d\d\.") as e:
            turn.failed("")
        self.assertEqual(e.exception.resets, turn.full)

    def test_the_free_limit_of_opencode_is_not_the_plan_of_the_student(self):
        free = "Internal error: Free usage limit reached. Connect a provider or subscribe to OpenCode Go to keep going, or switch models."
        turn = agents.Turn("opencode", self.data, "", None, "", lambda event: None)
        with self.assertRaises(agents.Failed) as e:
            turn.failed(free)
        self.assertEqual(
            (str(e.exception), e.exception.resets),
            ("OpenCode says the free usage limit is reached. Choose another model or try again later.", 0),
        )
        self.assertRaisesRegex(
            agents.Failed, "your plan's usage limit. Try again later", turn.failed, "Rate limit exceeded"
        )

    def test_codex_is_asked_when_a_used_up_limit_resets(self):
        events = self.wait(self.send("codex", "Use it up"))
        self.assertEqual([e.get("resetsAt") for e in events if "error" in e], [4000000000], events)

    def test_what_a_question_is_about_opens(self):
        def opened(path):
            status, headers, body = self.lib.route("/_library/ask/open", "file=" + quote(path))
            return status, headers.get("Location") or headers["Content-Type"], body

        page = "Terms/01. Fall 2030/Biology/Practice/2030-11-05 Cells.md"
        secret = ".compendium/config.yaml"
        for path in (page, secret, "Inbox/scan.png", "Inbox/page.html"):
            (self.data / path).parent.mkdir(parents=True, exist_ok=True)
            (self.data / path).touch()
        self.assertEqual(opened(page)[:2], (302, "/fall-2030/Biology/practice/2030-11-05%20Cells"))
        self.assertEqual(opened("Inbox/scan.png")[:2], (200, "image/png"))
        self.assertEqual(opened("Inbox/page.html")[:2], (200, "application/octet-stream"))
        for path in (secret, "../x", "Inbox/../" + secret, "Inbox/gone.png", ""):
            self.assertEqual(opened(path)[0], 404, path)

    def test_an_attached_file_goes_with_its_conversation(self):
        def attach(name):
            status, _, body = self.lib.attach(name, {"Origin": self.lib.address}, 5, io.BytesIO(b"hello"))
            self.assertEqual(status, 200)
            return self.data / json.loads(body)["path"]

        self.assertEqual(self.lib.attach("a.png", {"Origin": "http://elsewhere"}, 5, io.BytesIO(b"hello"))[0], 403)
        sent, dropped, old = (attach(n) for n in ("photo 1.png", "../../x.pdf", "old.pdf"))
        self.assertEqual((sent.name, sent.read_bytes(), dropped.parents[1]), ("photo 1.png", b"hello", sent.parents[1]))
        (self.data / "kept.md").write_text("", encoding="utf-8")
        path = sent.relative_to(self.data).as_posix()
        key = self.post("send", agent="claude", text="hello", about=[{"path": path}])["c"]
        self.wait(key)
        for file in (path, dropped.relative_to(self.data).as_posix(), "kept.md", ".compendium/conversations/x/y"):
            self.post("forget", file=file)
        self.assertEqual((sent.exists(), dropped.exists(), (self.data / "kept.md").exists()), (True, False, True))
        for file in (sent, old):
            os.utime(file.parent, (0, 0))
        attach("new.pdf")
        self.assertEqual((sent.exists(), old.exists()), (True, False))
        self.post("delete", c=key)
        self.assertFalse(sent.exists())

    def test_a_conversation_continues_once_its_limit_resets(self):
        def used_up(resets, agent="claude"):
            key = self.send(agent, "hello")
            self.wait(key)
            self.chats.chats[key].add({"ask": "Go on", "agent": agent, "model": "", "effort": "high", "about": []})
            self.chats.chats[key].add({"error": "Used up.", "resetsAt": resets})
            return key

        now = int(time.time())
        first, second, gone, taken, off = (used_up(now + 600 + n) for n in range(5))
        for key in (first, second, gone, taken, off):
            self.assertFalse(self.chats.busy())
            self.post("resume", c=key)
            self.assertEqual(
                (self.chats.chats[key].state, self.chats.chats[key].summary()["error"]), ("waiting", "Used up.")
            )
            self.post("cancel", c=key)
        for key in (first, second, gone, taken):
            self.post("resume", c=key)
        self.post("delete", c=gone)
        self.send("claude", "Never mind", taken)
        self.wait(taken)
        self.restart()  # the Library was off when the limits reset
        self.assertNotIn(gone, self.chats.chats)
        self.chats.resume(self.lib.renderer)
        self.assertEqual(self.chats.turns, 0)  # not yet
        with mock.patch.object(ask.time, "time", return_value=now + 900):
            self.chats.resume(self.lib.renderer)
            self.chats.resume(self.lib.renderer)
            self.assertEqual((self.chats.chats[first].state, self.chats.chats[second].state), ("running", "waiting"))
            self.assertEqual(self.chats.chats[first].turn.session, self.chats.chats[first].session)
            self.assertEqual(self.wait(first)[-1].get("end"), "done")
            self.chats.resume(self.lib.renderer)
            self.assertEqual(self.wait(second)[-1].get("end"), "done")
            self.chats.resume(self.lib.renderer)
        self.assertFalse(self.chats.busy())
        last = [[e for e in self.chats.chats[key].events if "ask" in e][-1] for key in (first, second, taken, off)]
        self.assertEqual([e["ask"] for e in last], ["Continue", "Continue", "Never mind", "Go on"])
        self.assertEqual(last[0]["effort"], "high")
        self.assertFalse((self.chats.folder / f"{gone}.jsonl").exists())
        self.post("resume", 409, c=first)  # it was answered
        self.post("resume", 404, c=gone)

    def test_an_answer_may_ask_a_question_with_choices(self):
        choices = "<choices>\n- [ ] One\n  <why>Too few.</why>\n- [x] Two\n</choices>\n"
        solution = "\n<solution>\nBecause.\n</solution>\n"

        def show(text):
            return ask.render(self.lib.renderer, text)

        out = show(f'Text.\n\n<problem id="q" marks="2">\n\nHow many?\n\n{choices}{solution}\n</problem>\n')
        self.assertIn("How many?", out)
        self.assertEqual(out.count('type="radio"'), 2)
        self.assertRegex(out, r'(?s)</form>\s*<details[^>]*data-kind="solution"')
        self.assertNotIn('class="problem', out)
        self.assertNotIn("Problem 1", out)
        # Each step of writing it shows the question, then the choices with the solution.
        text = f'Text.\n\n<problem id="q">\n\nHow many?\n\n{choices}{solution}\n</problem>\n'
        for n in range(1, len(text) + 1):
            now = ask.render(self.lib.renderer, text[:n], True)
            whole = "</problem>" in text[:n]
            self.assertEqual(("<form" in now, "Because" in now, "Too few" in now), (whole,) * 3, text[:n])
            for part in ("&lt;", "<pre", "[x]", "Two" if not whole else "<pre"):
                self.assertNotIn(part, now, text[:n])
        # One that the agent never closed shows once the answer has ended.
        self.assertIn("<form", show(text.replace("</problem>", "")))
        self.assertIn("a &lt; b", ask.render(self.lib.renderer, "a < b", True))
        # Without one right choice they are only listed.
        listed = show(f'<problem id="q">\n\nHow many?\n\n{choices.replace("[x]", "[ ]")}\n</problem>\n')
        self.assertNotIn("<form", listed)
        self.assertNotIn("Too few", listed)
        self.assertRegex(listed, "(?s)One.*Two")

    def test_other_questions_in_an_answer_are_text(self):
        out = ask.render(
            self.lib.renderer,
            """<exam id="e" time="5">

<set title="S">

Shared.

<problem id="a" title="Named">

<part id="x">

First?

</part>

<part id="y">

Second?

</part>

</problem>

<problem id="b">

Area?

```numeric Area
fields:
  - ["Rectangle", 1234, "Multiply."]
```

</problem>

</set>

</exam>

After.""",
        )
        for text in ("Shared.", "Named", "a. First?", "b. Second?", "Area?", "Rectangle", "After."):
            self.assertIn(text, out)
        for text in ("<form", '<section class="exam', "&lt;", "1234"):
            self.assertNotIn(text, out)

    def test_html_in_an_answer_is_text(self):
        out = ask.render(
            self.lib.renderer,
            "A <button data-process>Go</button>\n\n<style>h1 { color: red }</style>\n\nvector<int> and x<sub>2</sub>",
        )
        for tag in ("<button", "<style", "<int"):
            self.assertNotIn(tag, out)
        self.assertIn("&lt;button", out)
        self.assertIn("x<sub>2</sub>", out)

    def test_events_on_the_wire(self):
        key = self.send("claude", "hello")
        events = self.wait(key)
        handler = object.__new__(server.Handler)
        handler.command, handler.library = "GET", self.lib
        handler.request_version, handler.requestline = "HTTP/1.1", "GET / HTTP/1.1"
        handler.log_request = mock.Mock()
        for query, headers, expected in [
            (f"?c={key}&after=1", {}, events[1:]),
            (f"?c={key}&after=1", {"Last-Event-ID": "2"}, events[2:]),
            ("", {}, self.chats.summaries()),
        ]:
            handler.headers = Message()
            for name, value in ({"Host": "localhost:8642"} | headers).items():
                handler.headers[name] = value
            handler.path = ask.PREFIX + "events" + query
            handler.wfile = mock.Mock()
            handler.wfile.write.side_effect = [None, BrokenPipeError()]
            handler.do_GET()
            first, second = handler.wfile.write.call_args_list
            self.assertIn(b"text/event-stream", first.args[0])
            self.assertEqual(json.loads(second.args[0].split(b"data: ")[1]), {"events": expected, "state": "idle"})
        before = self.chats.summaries()
        self.chats.chats[key].events.insert(-1, {"text": "More."})
        self.assertEqual(self.chats.summaries(), before)  # the list is sent again only for what it shows
        handler.wfile = io.BytesIO()
        handler.headers.replace_header("Host", "example.org")
        handler.do_GET()
        self.assertIn(b"403", handler.wfile.getvalue())

    def test_render(self):
        def render(text):
            return self.post("render", text=text)["html"]

        text = "## Read\n\n$x^2$\n\n|A|B|\n|---|---|\n|1|2|\n\n```python\nx = 2\n```"
        result = render(text)
        for tag in ("<math", "<table", "<code"):
            self.assertIn(tag, result)
        ids = set(re.findall(' id="(.*?)"', result))
        self.assertTrue(ids)
        self.assertTrue(ids.isdisjoint(re.findall(' id="(.*?)"', render(text))))
        for opening in ("```dot", "~~~plot", "$$", "- ```dot", "```svg", "```activity Move"):
            part = render("Before\n\n" + opening + "\nunfinished")
            self.assertIn("Before", part)
            self.assertNotIn("unfinished", part)
        out = render("Before\n\n```dot\nno graph\n```\n\nAfter")
        self.assertIn("Before", out)
        self.assertIn("diagram-error", out)
        self.assertIn("After", out)
        for markup in (
            "<script>alert(1)</script>",
            '<img src="x" onerror="run()">',
            '<svg onload="run()"></svg>',
            '<iframe srcdoc="bad"></iframe>',
            "```activity test\n<script>let = = ;</script>\n```",
        ):
            self.assertNotRegex(render(markup), "<(script|img|svg|iframe)")
            self.assertRegex(render(markup), "&lt;(script|img|svg|iframe)")
        drawing = '<svg viewBox="0 0 9 9"><path d="M0 0h9"/></svg>'
        self.assertIn("<path", render(f"```svg\n{drawing}\n```"))
        self.assertNotIn("<path", render(drawing))
        for code in (
            f"{drawing}\n<button>Go</button>",
            '<svg onload="run()"></svg>',
            "<svg><script>run()</script></svg>",
        ):
            out = render(f"Before\n\n```svg\n{code}\n```")
            self.assertIn("diagram-error", out)
            self.assertNotRegex(out, 'onload="|<script|>Go<')

    def test_activity_runs_only_in_the_document_frame(self):
        text = '```activity Move\n<input id="side"><script>lab.draw(g => g.dot(0, 0));</script>\n```'
        out = self.post("render", text=text)["html"]
        self.assertIn('sandbox="allow-scripts"', out)
        self.assertIn("id=&quot;side&quot;", out)
        self.assertIn("default-src &#x27;none&#x27;", out)
        self.assertNotIn("<script>", out)
        self.assertNotIn("<script>", self.post("render", text=text + "\n\n<script>x()</script>")["html"])

    def test_links_to_files_open_their_library_pages(self):
        path = "Terms/01. Fall 2030/Biology/Practice/2030-11-05 Cells & roots.md"
        (self.data / path).parent.mkdir(parents=True)
        (self.data / path).touch()
        text = f"[Open]({quote(path)})\n\n[Missing](Degree.yaml)\n\n[Other](https://example.org/)"
        out = self.post("render", text=text)["html"]
        self.assertIn('href="/fall-2030/Biology/practice/2030-11-05%20Cells%20%26%20roots"', out)
        self.assertIn('data-file="' + path.replace("&", "&amp;") + '"', out)
        self.assertEqual(out.count("data-file="), 1)
        self.assertIn('href="https://example.org/"', out)

    def test_a_link_to_a_file_without_a_page_opens_its_folder(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        downloads = Path(tmp.name).resolve()
        (downloads / "My review.zip").touch()
        link = f"../{downloads.name}/My%20review.zip"
        text = f"[Review]({link})\n\n[Whole]({quote((downloads / 'My review.zip').as_posix())})\n\n[Gone](../gone.zip)\n\n[Inbox](/inbox)"
        out = self.post("render", text=text)["html"]
        self.assertEqual(out.count("data-folder="), 2)
        self.assertIn(f'data-link="{link}" data-folder="', out)
        self.assertEqual(out.count("href="), 1)
        uri = (downloads / "My review.zip").as_uri()
        self.assertIn(f'data-link="{uri}"', self.post("render", text=f"[Review]({uri})")["html"])
        self.assertNotIn("href", self.post("render", text=f"[Gone]({uri}x)")["html"])
        self.assertRegex(out, r'<a title="gone.zip is not there any more">Gone</a>')
        self.assertIn('href="/inbox"', out)
        self.chats.chats["one"] = chat = self.chats.new()
        chat.events += [{"ask": "Pack it"}, {"text": text[:12]}, {"text": text[12:]}]
        with mock.patch.object(ask.service, "show", return_value=True) as show:
            self.assertEqual(self.chats.show(link)[0], 200)
            show.assert_called_once_with(downloads)
            self.assertEqual(self.chats.show("../gone.zip")[0], 409)
            self.assertEqual(self.chats.show(f"../{downloads.name}")[0], 409)  # no answer links to it
            show.assert_called_once()
