"""The Degree page (/degree): the degree's progress, the grades of each term with
what-if grades for the courses in progress, and what can be taken next; and the planner
(/degree/plan), from Degree.yaml, Curriculum.yaml and each Term.yaml as
compendium.degree reads them. Both have the styles of pages/degree.css. Their scripts are
pages/degree.js and the one in pages/plan.html, over the rules in pages/degree-rules.js, and
pages/degree-update.js, which has the agent update the degree.
"""

from __future__ import annotations

import json
from decimal import Decimal
from urllib.parse import quote

from compendium import degree
from compendium.library import give
from compendium.library.addresses import DEGREE, INBOX
from compendium.library.forms import panel_page
from compendium.library.teaching import plural
from compendium.library.views import esc, fill, listing, page, part, problems_page

PLAN = DEGREE + "/plan"


def course_href(lib, term, code: str) -> str:
    """The address of a course of a term's record, or "" when it has none."""
    at = lib.addresses.by_folder.get(term.dir.name)
    return at.href + quote(code, safe="") + "/" if at and code in at.courses else ""


def meter(done: Decimal, doing: Decimal, need: Decimal, label: str) -> str:
    """A bar of what is passed and what is in progress, out of need."""

    def pct(x):
        return f"{min(Decimal(100), x * 100 / need):.2f}%" if need else "0%"

    return (
        f'<div class="dg-meter" role="img" aria-label="{esc(label)}"><span class="m-done" style="width: {pct(done)}"></span>'
        f'<span class="m-doing" style="width: {pct(min(doing, max(need - done, Decimal(0))))}"></span></div>'
    )


def measure(title: str, done: Decimal, doing: Decimal, need: Decimal, unit: str) -> str:
    n = degree.number
    text = f"{n(done)} of {n(need)} {unit}" + (f" · {n(doing)} in progress" if doing else "")
    return (
        f'<div class="dg-measure"><b>{esc(title)}</b><span class="dg-num">{esc(text)}</span>'
        + meter(done, doing, need, f"{title}: {text}")
        + "</div>"
    )


def overlap_note(d: degree.Data) -> str:
    """What to know of the courses counted in more than one of the pools shown, or "" without any."""
    shared = degree.counted_twice(d)
    if not shared:
        return ""
    which = ", ".join(shared) if len(shared) <= OVERLAPS_NAMED else f"{len(shared)} courses"
    return (
        f"{which} {'is' if len(shared) == 1 else 'are'} listed under more than one of these and counted in full toward "
        "each. Your university may not allow that."
    )


OVERLAPS_NAMED = 5  # how many courses in several pools the note names


# The groups of Eligible courses: each one's id, its name in short, and its heading.
GROUPS = [
    ("next-now", "Available now", "Can take now"),
    ("next-after", "After this {term}", "After you pass the required courses in progress"),
    ("next-confirm", "Needs confirmation", "Needs confirmation"),
    ("next-blocked", "Blocked", "Blocked"),
]


def grouped(d: degree.Data) -> dict[str, list[tuple[degree.Option, int]]]:
    """The courses not passed or in progress, as degree.ranked gives them, by the group they are in."""
    out: dict[str, list[tuple[degree.Option, int]]] = {key: [] for key, _, _ in GROUPS}
    for o, opens in degree.ranked(d):
        out[
            "next-blocked"
            if o.state == "blocked"
            else "next-confirm"
            if o.state == "unknown"
            else "next-after"
            if o.waits
            else "next-now"
        ].append((o, opens))
    return out


def progress_section(d: degree.Data, p: degree.Progress) -> str:
    """The credits, then what the degree requires in groups: the core courses, the elective
    pools, the majors and the minors. Beside them, how many courses can be taken, and the
    chain of core courses behind the least number of terms left."""
    n = degree.number
    remaining = max(p.need - p.passed - p.in_progress, Decimal(0))
    label = f"Credits: {n(p.passed)} of {n(p.need)} earned, {n(p.in_progress)} in progress, {n(remaining)} remaining"
    notes = []
    pending = d.pending()
    if ungraded := [a for a in p.missing if a.code in pending]:
        notes.append(
            f'<a href="#grades">{plural(len(ungraded), "grade")} missing</a> from earlier {d.word}s. '
            f"{esc(', '.join(a.code for a in ungraded))} {'counts' if len(ungraded) == 1 else 'count'} as in progress until you add the missing grades."
        )
    if d.grades.retakes == "latest" and (
        retaken := [code for code, a in d.latest().items() if not a.grade and code in d.passed()]
    ):
        notes.append(
            f"{esc(', '.join(retaken))} {'counts' if len(retaken) == 1 else 'count'} as passed until the retake has a grade."
        )
    if d.unlisted:
        one = len(d.unlisted) == 1
        notes.append(
            f"{esc(listing(d.unlisted))} {'isn’t' if one else 'aren’t'} in your curriculum, so {'its' if one else 'their'} credits aren’t counted."
        )
    credits = (
        f'<h3 class="dg-big">Credits</h3><p class="dg-total">{n(p.passed)} <span>of {n(p.need)}</span></p>'
        + meter(p.passed, p.in_progress, p.need, label)
        + f'<p class="dg-legend"><span class="is-done">{n(p.passed)} earned</span>'
        + (f'<span class="is-doing">{n(p.in_progress)} in progress</span>' if p.in_progress else "")
        + f"<span>{n(remaining)} remaining</span></p>"
        + "".join(f'<p class="dg-help">{x}</p>' for x in notes)
    )

    core = [c for c, x in d.courses.items() if x.get("core")]
    needs = ""
    if core:
        needs = measure(
            "Core courses",
            Decimal(len(core) - len(p.core_left)),
            Decimal(len(p.core_in_progress)),
            Decimal(len(core)),
            "passed",
        )
    declared = d.degree.get("student", {})
    pools: dict[str, list[str]] = {}
    for pool in p.pools:
        heading = {"elective pool": "Elective pools", "major": "Majors", "minor": "Minors"}[pool.kind]
        if pool.kind != "elective pool" and not declared.get(pool.kind + "s"):
            heading += " on offer, none declared"
        pools.setdefault(heading, []).append(measure(pool.name, pool.passed, pool.in_progress, pool.need, "credits"))
    needs += "".join(f'<div class="dg-measures"><h4>{esc(h)}</h4>{"".join(ms)}</div>' for h, ms in pools.items())
    if note := overlap_note(d):
        needs += f'<p class="dg-help">{esc(note)}</p>'
    if needs:
        needs = f'<div class="dg-needs"><h3 class="dg-big">Requirements</h3>{needs}</div>'

    counts = {key: len(opts) for key, opts in grouped(d).items()}
    states = "".join(
        "<li>"
        + (
            f'<a href="#{key}">{name.format(term=esc(d.word))}<b>{counts[key]}</b></a>'
            if counts[key]
            else f"<span>{name.format(term=esc(d.word))}<b>0</b></span>"
        )
        + "</li>"
        for key, name, _ in GROUPS
    )
    aside = f'<h3 class="dg-big">Course eligibility</h3><ul class="dg-states">{states}</ul>'
    if p.chain:
        steps = "".join(
            f'<li><a href="#c-{esc(c)}"><b>{esc(c)}</b><span>{esc(d.courses[c]["name"])}</span></a></li>'
            for c in p.chain
        )
        aside += (
            f'<h3 class="dg-big">Longest prerequisite chain</h3><p class="dg-help">At least {plural(len(p.chain), f"more {d.word}")} to finish '
            "the core courses: each course here requires the one above it.</p>"
            f'<ol class="chain">{steps}</ol>'
        )
    return (
        f'<section id="progress" class="dg-progress"><h2 tabindex="-1">Progress</h2>'
        f'<div class="dg-split"><div>{credits}{needs}</div><aside>{aside}</aside></div></section>'
    )


RETAKES = {  # how the mean of all grades counts a course taken more than once
    "latest": "counts the latest grade of a course you retook.",
    "best": "counts the best grade of a course you retook.",
    "all": "counts every grade of a course you retook.",
}


def grades_section(lib, d: degree.Data, p: degree.Progress) -> str:
    """Each term's courses and grades, the latest first, with its GPA and the CGPA
    after it. Active terms' courses without a grade can be given one to see
    what the GPA and CGPA would be (pages/degree.js; nothing is saved)."""
    if not p.terms:
        return ""
    attempts = d.attempts()
    show_forecast = True
    mean, overall, numeric = d.grades.mean, d.grades.overall, d.grades.numeric
    options = "".join(f'<option value="{esc(g)}">{esc(g)}</option>' for g in d.grades.named)
    terms = []
    for t in reversed(p.terms):
        live = bool(d.grades) and t.term.number in d.active and any(not a.grade for a in t.attempts)
        rows = []
        for a in t.attempts:
            c = d.courses[a.code]
            credits = Decimal(c["credits"])
            href = course_href(lib, t.term, a.code)
            name = f'<a href="{esc(href)}">{esc(c["name"])}</a>' if href else esc(c["name"])
            if a.grade:
                grade = f'<span class="dg-grade">{esc(a.grade)}</span>'
            elif live:
                grade = (
                    f'<input type="number" class="input what-if" data-code="{esc(a.code)}" min="{min(numeric["best"], numeric["worst"], key=Decimal)}" '
                    f'max="{max(numeric["best"], numeric["worst"], key=Decimal)}" step="any" autocomplete="off" aria-label="What-if grade for {esc(a.code)}">'
                    if numeric
                    else f'<select class="input what-if" data-code="{esc(a.code)}" data-picker data-picker-align="end" autocomplete="off" aria-label="What-if grade for {esc(a.code)}">'
                    f'<option value="">—</option>{options}</select>'
                )
            elif a not in p.missing:
                grade = "—"
            else:
                grade = '<span class="missing">Missing</span>'
            rows.append(
                f'<tr data-code="{esc(a.code)}"><td class="dg-code">{esc(a.code)}</td><td>{name}</td>'
                + (
                    '<td class="dg-num">—</td>'
                    if a.code in d.unlisted
                    else f'<td class="dg-num">{degree.number(credits)}<span class="dg-unit"> credit{"" if credits == 1 else "s"}</span></td>'
                )
                + f"<td>{grade}</td></tr>"
            )
        stats = (
            f"<span>{mean} <b data-gpa>{t.gpa[0] if t.gpa else '—'}</b></span>"
            f"<span>{overall} <b data-cgpa>{t.cgpa[0] if t.cgpa else '—'}</b></span>"
        )
        at = lib.addresses.by_folder.get(t.term.dir.name)
        title = f'<a href="{esc(at.href)}">{esc(t.term.name)}</a>' if at else esc(t.term.name)
        forecast = (
            (
                f'<div class="dg-forecast needs-js"><p>Try grades for the courses in progress to estimate your {mean if mean == "GPA" else "average"}. '
                'Your record stays unchanged.</p><button type="button" class="btn btn-small" data-act="reset">Reset</button></div>'
            )
            if live and show_forecast
            else ""
        )
        current = f' data-current="{t.term.number}"' if live else ""
        if live:
            show_forecast = False
        terms.append(
            forecast
            + f'<div class="dg-term"{current}><div class="dg-term-head"><h3>{title}</h3>'
            + (
                f'<p class="dg-stats" aria-live="polite" aria-atomic="true"><span class="dg-projected" hidden>Projected</span>{stats}</p>'
                if live
                else f'<p class="dg-stats">{stats}</p>'
            )
            + f'</div><table class="dg-grades"><thead><tr><th>Code</th><th>Course</th><th>Credits</th><th>Grade</th></tr></thead>'
            f"<tbody>{''.join(rows)}</tbody></table></div>"
        )
    data = {
        "points": {g: e.get("points") for g, e in d.grades.named.items()},
        "numeric": bool(numeric),
        "retakes": d.grades.retakes,
        "lower": d.grades.lower_is_better,
        "credits": {c: x["credits"] for c, x in d.courses.items()},
        "terms": [{"number": t.term.number, "attempts": [[a.code, a.grade] for a in t.attempts]} for t in p.terms],
    }
    missing = ""
    if p.missing:
        missing = (
            '<p class="notice">Grades missing: '
            + "; ".join(f"{esc(a.term.name)} {esc(a.code)}" for a in p.missing)
            + "</p>"
        )
    retaken = len({a.code for a in attempts}) < len(attempts)
    note = (
        ""
        if not retaken
        else (
            f'<p class="dg-help">The {overall if overall == "CGPA" else "overall average"} {RETAKES[d.grades.retakes]}'
            + ("" if "retakes" in d.degree else " If your university counts them another way, tell your agent.")
            + "</p>"
        )
    )
    return (
        f'<section id="grades"><h2 tabindex="-1">Grades</h2>{missing}<div class="dg-terms">{"".join(terms)}</div>{note}'
        f'<script type="application/json" id="grades-data">{as_json(data)}</script></section>'
    )


def as_json(data) -> str:
    """Data as JSON for a script element."""
    return json.dumps(data).replace("</", "<\\/")


def condition(cond: dict, d: degree.Data, passed: set, pending: set, options: set) -> str:
    """A condition of requires as list items, each with how it stands: a course passed, in
    progress or not passed, the credits so far, a major or minor declared or not, and
    what the Library cannot check."""

    def item(what, state, ask=False):
        return f"<li>{what}<small{' class="dg-ask"' if ask else ''}>{state}</small></li>"

    if "courses" in cond:
        return "".join(
            item(
                course_label(code, d, options),
                "Passed" if code in passed else "In progress" if code in pending else "Not passed",
            )
            for code in cond["courses"]
        )
    if "credits" in cond:
        now, then, need = d.credits(passed), d.credits(passed | pending), Decimal(cond["credits"])
        state = f"{degree.number(now)} passed" + (
            f", {degree.number(then - now)} in progress" if then > now and now < need else ""
        )
        return item(f"{degree.number(need)} credits passed", state)
    if "other" in cond:
        return item(esc(cond["other"]), "Needs confirmation", True)
    kind = "major" if "major" in cond else "minor"
    held = set(d.degree.get("student", {}).get(kind + "s", [])) & set(cond[kind])
    return item(f"The {kind} {esc(degree.either(cond[kind]))}", "Declared" if held else "Not declared")


def course_label(code: str, d: degree.Data, options: set) -> str:
    """A course's code and name, linked to its row when it has one."""
    label = f"<b>{esc(code)}</b> {esc(d.courses[code]['name'])}"
    return f'<a href="#c-{esc(code)}">{label}</a>' if code in options else label


def next_section(d: degree.Data) -> str:
    """The courses not passed or in progress in the groups of GROUPS, each opening to what
    it requires and the courses that require it."""
    passed, pending = d.passed(), d.pending()
    direct: dict[str, list[str]] = {}
    for code, c in d.courses.items():
        for r in sorted(degree.required(c)):
            direct.setdefault(r, []).append(code)
    groups = grouped(d)
    codes = {o.code for opts in groups.values() for o, _ in opts}

    def row(o: degree.Option, n: int) -> str:
        c = d.courses[o.code]
        reqs = "".join(condition(r, d, passed, pending, codes) for r in c.get("requires", []))
        by = "".join(f"<li>{course_label(x, d, codes)}</li>" for x in direct.get(o.code, []))
        notes = o.notes[1:] if o.waits else o.notes
        ask = ' class="dg-ask"' if o.state == "unknown" else ""
        why = (f"<span>After {esc(', '.join(o.waits))}</span>" if o.waits else "") + "".join(
            f"<span{ask}>{esc(x[:1].upper() + x[1:])}</span>" for x in notes
        )
        more = (
            f"<div><h4>Requires</h4><ul>{reqs}</ul></div>" if reqs else "<div><h4>Requires</h4><p>Nothing</p></div>"
        ) + (f"<div><h4>Required by</h4><ul>{by}</ul></div>" if by else "")
        return (
            f'<li><details class="dg-opt fold" id="c-{esc(o.code)}"><summary>'
            f'<span class="dg-code">{esc(o.code)}</span><span class="dg-name">{esc(c["name"])}'
            + ("<small>Core</small>" if c.get("core") else "")
            + "</span>"
            f'<span class="dg-num">{esc(degree.credits(Decimal(c["credits"])))}</span>'
            + (
                f'<span class="dg-num dg-opens" title="Courses that need it, directly or through others">{n} need it</span>'
                if n
                else ""
            )
            + (f'<span class="dg-whys">{why}</span>' if why else "")
            + f'</summary><div class="dg-more">{more}</div></details></li>'
        )

    out = []
    for key, _, title in GROUPS:
        if rows := groups[key]:
            note = (
                '<p class="dg-help">Open each course to see which requirements Compendium can’t verify.</p>'
                if key == "next-confirm"
                else ""
            )
            out.append(
                f'<div class="dg-group" id="{key}"><h3>{title}<span class="count">{len(rows)}</span></h3>{note}'
                f'<ul class="dg-opts">{"".join(row(*x) for x in rows)}</ul></div>'
            )
    if out:
        choices = "".join(
            f'<option value="{key}">{name.format(term=esc(d.word))}</option>' for key, name, _ in GROUPS if groups[key]
        )
        out.insert(
            0,
            '<div class="dg-filters needs-js"><input type="search" class="input dg-find" placeholder="Course name or code" '
            'aria-label="Find courses" autocomplete="off"><select class="input dg-filter" data-picker autocomplete="off" aria-label="Eligibility">'
            f'<option value="">All courses</option>{choices}</select></div>'
            '<div role="status"><p class="dg-help dg-none" hidden>No matching courses.</p></div>',
        )
    else:
        out.append('<p class="dg-help">You’ve passed or started every course in your curriculum.</p>')
    return f'<section id="next"><h2 tabindex="-1">Eligible courses</h2>{"".join(out)}</section>'


def frame(lib, d: degree.Data, p: degree.Progress, body: str, planning: bool = False) -> str:
    """What the Degree page and the planner have in common round body: their styles, the
    program, what updates the degree (degree-update.js), and the links to the degree's sections and the plan."""
    meta = [f"{degree.number(p.passed)} of {degree.number(p.need)} credits"]
    if p.chain:
        meta.append(f"at least {plural(len(p.chain), f'more {d.word}')}")
    busy = updating(lib)
    head = (
        f'<header class="head"><h1>Degree</h1><div class="dg-line"><details class="dg-program more"><summary>{esc(d.degree.get("program") or "Program details")}</summary>'
        + (f"<p>{esc(d.degree['university'])}</p>" if d.degree.get("university") else "")
        + f'<p class="meta">{"".join(f"<span>{esc(m)}</span>" for m in meta)}</p></details>'
        f'<button type="button" class="act needs-js" data-update aria-expanded="false" aria-controls="dg-update"{" hidden" if busy else ""}>Update degree/grades</button>'
        f'<a class="act" href="{INBOX}" data-updating{"" if busy else " hidden"}>Updating…</a></div></header>'
        f'<section class="dg-update" id="dg-update" aria-labelledby="dg-new" hidden><div><h2 id="dg-new">What’s new?</h2><button type="button" class="btn btn-quiet btn-small" data-update-cancel>Cancel</button></div>'
        + give.box(
            "degree",
            "Update",
            "What’s new?",
            "Update my degree and grades from this.",
            example="New grades, a transcript or a changed curriculum",
        )
        + "</section>"
    )
    at = DEGREE if planning else ""
    tabs = (
        '<div class="tabrow"><nav class="tabs" aria-label="Degree">'
        f'<a href="{at}#progress">Progress</a>'
        + (f'<a href="{at}#grades">Grades</a>' if p.terms else "")
        + f'<a href="{at}#next">Eligible courses</a><a href="{PLAN}"{' aria-current="page"' if planning else ""}>{esc(d.word.capitalize())} plan</a></nav></div>'
    )
    return f'<style>\n{fill("degree.css", {})}</style>\n<div class="degree">{head}{tabs}<div class="tabbed">{body}</div></div>'


LEAD = "Add your transcript or curriculum as a file, photo or link. Your agent will set up your Degree page."


def updating(lib) -> bool:
    """Whether a job that changes the degree is under way or to come."""
    return any(c.job == "degree" for c in lib.ask.jobs("queued", "running", "waiting"))


def form() -> str:
    """What has the agent set the degree up from what the student gives: on the Degree page without a curriculum, and in setup."""
    return f'<div class="given">{give.box("degree", "Set up", "Your transcript or curriculum", "Set up my degree from this.")}</div>'


def degree_page(lib) -> tuple[int, str]:
    """Status and HTML of the Degree page: what sets it up without a
    Curriculum.yaml, the problems when the degree's files fail their checks."""
    if not (lib.data / degree.CURRICULUM).is_file():
        if updating(lib):
            return 200, panel_page(lib, "Degree", f'<p><a class="act" href="{INBOX}">Setting up…</a></p>', at="degree")
        return 200, panel_page(lib, "Degree", form(), lead=LEAD, at="degree", script=part("give.js"))
    d, errors = degree.read(lib.data, shown=True)
    if d is None:
        return 422, problems_page(lib, "Degree", [e.replace(f"{lib.data}/", "") for e in errors])
    p = degree.progress(d)
    body = progress_section(d, p) + grades_section(lib, d, p) + next_section(d)
    scripts = f"\n<script>\n{fill('degree-rules.js', {})}</script>\n<script>\n{fill('degree.js', {})}</script>"
    return 200, page(
        lib,
        "Degree",
        frame(lib, d, p, body) + scripts,
        "degree",
        script=part("give.js") + "\n" + part("degree-update.js"),
    )


PLANNED_NAMES = 24


def plan_page(lib) -> tuple[int, str]:
    """Status and HTML of the planner: the facts it checks a plan against, as JSON for
    its script (pages/plan.html), which keeps the plan in the browser alone."""
    if not (lib.data / degree.CURRICULUM).is_file():
        return degree_page(lib)
    d, errors = degree.read(lib.data, shown=True)
    if d is None:
        return 422, problems_page(lib, "Degree", [e.replace(f"{lib.data}/", "") for e in errors])
    passed = d.passed()
    deps = degree.dependents(d.courses)
    student = d.degree.get("student", {})
    facts = {
        "term": d.word,
        "after": d.terms[-1].name if d.terms else "",
        "next": {
            "number": d.terms[-1].number + 1 if d.terms else 1,
            "names": degree.names_after(d.degree.get("terms", []), d.terms[-1].name, PLANNED_NAMES) or []
            if d.terms
            else [],
        },
        "need": d.curriculum["credits"],
        "courses": {
            c: {
                "name": x["name"],
                "credits": x["credits"],
                "core": bool(x.get("core")),
                "requires": x.get("requires", []),
                "opens": len(deps[c] - passed),
            }
            for c, x in d.courses.items()
        },
        "passed": sorted(passed),
        "pending": sorted(d.pending() | {a.code for a in d.attempts() if a.term.number in d.future and not a.grade}),
        "declared": {"major": student.get("majors", []), "minor": student.get("minors", [])},
        "pools": [
            {"kind": kind, "name": p["name"], "need": p["credits"], "courses": p["courses"]}
            for kind, p in degree.pools_followed(d)
        ],
        "overlap": overlap_note(d),
        "degree": DEGREE,
    }
    body = fill(
        "plan.html",
        {
            "TERM": esc(d.word),
            "WORD": esc(d.word.capitalize()),
            "DATA": as_json(facts),
            "RULES": fill("degree-rules.js", {}).rstrip(),
        },
    )
    return 200, page(
        lib,
        f"{d.word.capitalize()} plan",
        frame(lib, d, degree.progress(d), body, planning=True),
        "degree",
        script=part("give.js") + "\n" + part("degree-update.js"),
    )
