"""Agents: which of the student's agents are ready, and how to install and sign in to the others. It is in
Settings, and in setup before the steps."""

from __future__ import annotations

import re
import sys
import threading
import time

from compendium import agents
from compendium.library.forms import Refused, copied
from compendium.library.views import esc, icon, listing, makers, part

TITLE = "Agents"
LEAD = ""
ADDRESS = "/settings/agents"
RECENT, NOW = 60, 10  # seconds for which a check says how the agents are: under Settings, and as their page opens
SYSTEM = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
# Each agent: its logo, what it is, its own guide, and the commands that install it by system.
# They are those of its own documentation, and a system for which that has none has none here.
AGENTS = {
    "claude": (
        "claudecode",
        "Anthropic’s agent. Comes with any paid Claude plan.",
        "https://code.claude.com/docs/en/quickstart",
        {
            "linux": "curl -fsSL https://claude.ai/install.sh | bash",
            "macos": "curl -fsSL https://claude.ai/install.sh | bash",
            "windows": "irm https://claude.ai/install.ps1 | iex",
        },
    ),
    "codex": (
        "codex",
        "OpenAI’s agent. Included in paid ChatGPT plans.",
        "https://learn.chatgpt.com/docs/codex/cli",
        {
            "linux": "curl -fsSL https://chatgpt.com/codex/install.sh | sh",
            "macos": "curl -fsSL https://chatgpt.com/codex/install.sh | sh",
            "windows": 'powershell -ExecutionPolicy ByPass -c "irm https://chatgpt.com/codex/install.ps1 | iex"',
        },
    ),
    "opencode": (
        "opencode",
        "Open source. Works with most AI providers, or local models.",
        "https://opencode.ai/docs/",
        {
            "linux": "curl -fsSL https://opencode.ai/v2/install | bash",
            "macos": "curl -fsSL https://opencode.ai/v2/install | bash",
        },
    ),
    "antigravity": (
        "antigravity",
        "Google’s agent. Included in Google AI plans.",
        "https://antigravity.google/docs/getting-started/?tab=cli",
        {
            "linux": "curl -fsSL https://antigravity.google/cli/install.sh | bash",
            "macos": "curl -fsSL https://antigravity.google/cli/install.sh | bash",
            "windows": "irm https://antigravity.google/cli/install.ps1 | iex",
        },
    ),
}
TERMINAL = "PowerShell" if SYSTEM == "windows" else "a terminal"  # the commands for Windows are PowerShell's
TICK = (
    '<svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.6" '
    'stroke-linecap="round" stroke-linejoin="round"><path d="m3.5 8.5 3 3 6-7"/></svg>'
)
checking = threading.Lock()
last: tuple[float, list[dict]] = (0, [])  # when the agents were last checked, and how they were


def checked(recent: float = RECENT) -> list[dict]:
    """agents.status() of every agent, from the last check when that is no older than recent seconds."""
    global last
    with checking:
        if not last[1] or time.monotonic() - last[0] > recent:
            found = agents.statuses()
            last = time.monotonic(), found
        return last[1]


def summary(lib) -> str:
    ready = [s["name"] for s in checked() if s["usable"]]
    if not ready:
        return "None is ready yet"
    return listing(ready) + (" is ready" if len(ready) == 1 else " are ready")


def state_of(status: dict) -> str:
    """ready, absent, out for one not signed in, or other for one whose reason says what it needs."""
    if status["usable"]:
        return "ready"
    if not status["installed"]:
        return "absent"
    return "out" if status["reason"] == agents.sign_in(status["id"]) else "other"


def said(status: dict, setup: bool) -> str:
    """What the row of an agent says of it. In setup it is not said that one is not installed."""
    state = state_of(status)
    if state == "other":
        return re.sub(r"`(.+?)`", r"<code>\1</code>", esc(status["reason"].rstrip(".")))
    return {"ready": f"{TICK}Ready", "absent": "" if setup else "Not installed", "out": "Not signed in"}[state]


def steps(status: dict, setup: bool) -> str:
    """What is left to do for an agent, and its own guide."""
    name, state = status["name"], state_of(status)
    _, _, guide, install = AGENTS[status["id"]]
    sign_in = agents.AGENTS[status["id"]][2]
    link = f'<a class="act" href="{guide}" target="_blank" rel="noopener">{{}}</a>'
    goes_on = "Once you’ve signed in, setup continues automatically." if setup and state in ("absent", "out") else ""
    if state == "absent" and SYSTEM not in install:
        return f"<p>Install {name} and sign in, following {link.format('its own guide')}.</p>" + (
            f"<p>{goes_on}</p>" if goes_on else ""
        )
    todo = {
        "absent": f"<p>1. Open {TERMINAL} and install it:</p>{copied(install.get(SYSTEM, ''))}<p>2. Sign in:</p>{copied(sign_in)}",
        "out": f"<p>Open a terminal and sign in:</p>{copied(sign_in)}",
    }.get(state, "")
    return f"{todo}<p>{goes_on}{' ' if goes_on else ''}{link.format(f'{name}’s own guide')}</p>"


def drawn(setup: bool, recent: float = NOW) -> list[dict]:
    """How each agent is now, and what its row then says and holds."""
    return [
        {"id": s["id"], "state": state_of(s), "said": said(s, setup), "steps": steps(s, setup)} for s in checked(recent)
    ]


def form(lib, setup: bool = False) -> str:
    """The agents, one of them open: the first to sign in to, or in setup, without one, the first."""
    rows = drawn(setup)
    first = next(
        (r["id"] for r in rows if r["state"] == "out"),
        "" if not setup or any(r["state"] == "ready" for r in rows) else rows[0]["id"],
    )
    logos, names = makers(), {k: v[0] for k, v in agents.AGENTS.items()}
    listed = "".join(
        f'<details class="ag" name="agent" data-agent="{r["id"]}" data-state="{r["state"]}"{" open" if r["id"] == first else ""}><summary>{icon("next")}'
        f'<span class="ag-logo">{logos[AGENTS[r["id"]][0]]}</span><span><b>{names[r["id"]]}</b><small>{AGENTS[r["id"]][1]}</small></span>'
        f'<em role="status">{r["said"]}</em></summary><div>{r["steps"]}</div></details>'
        for r in rows
    )
    return f'<style>\n{part("agents.css")}\n</style>\n<div class="panel ags" data-agents="{ADDRESS}"{" data-setup" if setup else ""}>{listed}</div>'


def script() -> str:
    return part("agents.js")


def save(lib, sent: dict) -> dict:
    """How the agents are now, which the page asks for while it is open: {"do": "check"}, with "setup" in setup."""
    if sent.get("do") != "check":
        raise Refused("Compendium couldn’t read the request.")
    return {"agents": drawn(sent.get("setup") is True, 2)}
