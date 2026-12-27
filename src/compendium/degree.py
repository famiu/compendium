"""Check the degree's curriculum, and report what the user can take and how far the degree is.

Usage: compendium degree COMMAND [COMPENDIUM_FOLDER]

Without a folder, the commands take the one holding the working directory.

Commands:
  check   validate Curriculum.yaml against the skill's references/curriculum.schema.json,
          and across the compendium folder: every course a condition or pool names is
          in the curriculum, no course requires itself through others, every major
          and minor a condition or Degree.yaml names exists, every course of each
          Term.yaml is in the curriculum, and every grade is one Degree.yaml's
          grades or numeric_grades gives
  status  the courses the user can take, and the degree's progress

Courses come from each Term.yaml under Terms/, in order of number; a
dropped course is not an attempt. retakes in Degree.yaml says which attempts at a
course count: the latest graded one, whose grade replaces the earlier ones, the
best, or all. With best or all, a course passed once stays passed. A course whose
latest attempt has no grade is in progress, unless an earlier attempt passed it:
it counts as passed until the retake has a grade.

status lists every course of the curriculum not passed or in progress as one the
user can take, one blocked by a condition that does not hold, or one that
depends on what cannot be checked (an other condition). A major or minor
condition holds only for one declared in Degree.yaml: with none declared, it
does not. Courses in progress count as passed, and what depends on them says "if
you pass" them. Each course shows how many courses require it, directly or
through others. Progress gives the credits passed, the core courses left, each
elective pool and each declared major and minor (each offered one while none is
declared), the longest chain of courses left that core courses need, each
requiring the one before, which takes at least as many more terms, the GPA
of each term and the CGPA (averages, on a numeric scale), and the courses of
earlier terms still without a grade. A term's GPA counts its graded courses;
the CGPA counts each course's grades as retakes says. Grades without points count toward
neither. status checks first and stops on errors; neither command writes anything.
"""

from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from dataclasses import dataclass, field
from functools import cache
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from compendium import config, folders, records, resolve
from compendium.grades import Scale

CURRICULUM = "Curriculum.yaml"


@dataclass
class Attempt:
    term: resolve.Term
    code: str
    grade: str | None


YEAR = re.compile(r"\{(yyyy|yy)(\+1)?\}")  # the placeholders of terms in Degree.yaml


def names_after(formats: list[str], name: str, n: int) -> list[str] | None:
    """The names of the n terms after the one called name, from the formats of a year's terms
    in order (terms in Degree.yaml); None when name fits none of them."""

    def named(i: int) -> str:
        """The i-th term, counted from the first one of year 0."""
        year, at = divmod(i, len(formats))
        return YEAR.sub(lambda m: f"{year + bool(m[2]):04}"[-len(m[1]) :], formats[at])

    # A name with two digits of the year fits one year in each century: the one nearest to now.
    now = dt.date.today().year
    for year in sorted(range(1000, 3000), key=lambda y: abs(y - now)):
        for i in range(year * len(formats), (year + 1) * len(formats)):
            if named(i) == name:
                return [named(i + k) for k in range(1, n + 1)]
    return None


def grades_of(attempts: list[Attempt]) -> dict[str, list[str]]:
    """Each course's grades, the earliest first."""
    out: dict[str, list[str]] = {}
    for a in attempts:
        if a.grade:
            out.setdefault(a.code, []).append(a.grade)
    return out


@dataclass
class Data:
    degree: dict
    curriculum: dict
    courses: dict[str, dict]  # code -> the curriculum's entry
    terms: list[resolve.Term]  # in order of number
    grades: Scale
    active: set[int]
    future: set[int]
    unlisted: list[str]  # the student's courses that the curriculum lacks, in courses without credits

    @property
    def word(self) -> str:
        """What the university calls a term."""
        return self.degree.get("term", "semester")

    def attempts(self) -> list[Attempt]:
        return [Attempt(s, c.code, c.grade) for s in self.terms for c in s.courses.values() if not c.dropped]

    def latest(self) -> dict[str, Attempt]:
        """Each course's latest attempt, excluding future registrations."""
        return {a.code: a for a in self.attempts() if a.grade or a.term.number not in self.future}

    def passed(self) -> set[str]:
        return {code for code, grades in grades_of(self.attempts()).items() if self.grades.passed(grades)}

    def pending(self) -> set[str]:
        """Courses in progress: their latest attempt has no grade, and no earlier one passed."""
        return {code for code, a in self.latest().items() if not a.grade} - self.passed()

    def credits(self, codes: set[str]) -> Decimal:
        return sum((Decimal(self.courses[c]["credits"]) for c in codes), Decimal(0))


def read(data_dir: Path, shown: bool = False) -> tuple[Data | None, list[str]]:
    """Read and check the degree's files. Returns the data (None on errors) and the errors. To be shown to the student,
    what they can change on the site is no error: a course that the curriculum lacks and a term named like no other."""
    deg, errors = records.read_degree(data_dir)
    path = data_dir / CURRICULUM
    cur, cur_errors = records.read_checked(path, "curriculum.schema.json")
    errors += cur_errors
    terms: list[resolve.Term] = []
    for _, term_dir in folders.term_dirs(data_dir):
        term_path = term_dir / "Term.yaml"
        if not term_path.is_file():
            continue
        term = None
        if not records.read_checked(term_path, "term.schema.json")[1]:
            try:
                term = resolve.load(term_dir)
            except (ValueError, KeyError):
                pass
        if term:
            terms.append(term)
        else:
            errors.append(f"{term_path}: not valid; run `compendium term check` on its folder")
    if deg is None or cur is None:
        return None, errors

    def err(msg: str) -> None:
        errors.append(f"{path}: {msg}")

    courses: dict[str, dict] = {}
    for c in cur["courses"]:
        if c["code"] in courses:
            err(f"course {c['code']} is listed more than once")
        courses[c["code"]] = c
    pools = {kind: {p["name"]: p for p in cur.get(kind, [])} for kind in ("electives", "majors", "minors")}
    for kind in pools:
        names = [p["name"] for p in cur.get(kind, [])]
        for name in sorted({n for n in names if names.count(n) > 1}):
            err(f"{kind}: {name} is listed more than once")
        for p in cur.get(kind, []):
            for code in p["courses"]:
                if code not in courses:
                    err(f"{kind}: {p['name']}: {code} is not in courses")
    for c in cur["courses"]:
        for cond in c.get("requires", []):
            for code in cond.get("courses", []):
                if code not in courses:
                    err(f"{c['code']}: requires {code}, which is not in courses")
            for kind in ("major", "minor"):
                for name in cond.get(kind, []):
                    if name not in pools[kind + "s"]:
                        err(f"{c['code']}: requires the {kind} {name}, which is not in {kind}s")
    for code in cycle(courses):
        err(f"{code} requires itself, through the courses it requires")
    student = deg.get("student", {})
    for kind in ("majors", "minors"):
        for name in student.get(kind, []):
            if name not in pools[kind]:
                errors.append(f"{data_dir / 'Degree.yaml'}: student.{kind}: {name} is not in {kind} in {CURRICULUM}")
    if deg.get("terms") and terms and not shown:
        latest = max(terms, key=lambda s: s.number)
        if names_after(deg["terms"], latest.name, 0) is None:
            errors.append(
                f"{data_dir / 'Degree.yaml'}: terms: the latest term, {latest.name!r}, is named like none of them:"
                " correct terms, or the term's name"
            )
    grades = Scale.of(deg)
    unlisted: list[str] = []
    for term in terms:
        for c in term.courses.values():
            where = f"{term.dir / 'Term.yaml'}: {c.code}"
            if c.code not in courses and shown:
                courses[c.code] = {"code": c.code, "name": c.name, "credits": "0"}
                if not c.dropped:
                    unlisted.append(c.code)
            elif c.code not in courses:
                errors.append(f"{where} is not in {CURRICULUM}: add it, with its credits")
            if c.grade and not grades.has(c.grade):
                errors.append(f"{where}: grade {c.grade!r} is not {grades.described()} in Degree.yaml")
    if errors:
        return None, errors
    terms.sort(key=lambda s: s.number)
    today = resolve.today_in(data_dir)
    selection = resolve.select(terms, today)
    dated = [s.number for s in terms if s.first_class]
    active = {s.number for s in selection.terms} if selection.state == "active" or not dated else set()
    future = {s.number for s in terms if s.first_class and s.first_class > today}
    if dated:
        future.update(
            s.number
            for s in terms
            if not s.first_class and s.number > max(dated) and not any(c.grade for c in s.courses.values())
        )
    return Data(deg, cur, courses, terms, grades, active, future, unlisted), errors


def required(course: dict) -> set[str]:
    """The courses a course's conditions name."""
    return {code for cond in course.get("requires", []) for code in cond.get("courses", [])}


def cycle(courses: dict[str, dict]) -> list[str]:
    """The courses that require themselves, directly or through others."""
    out = []
    for code in courses:
        seen, todo = set(), list(required(courses[code]))
        while todo:
            c = todo.pop()
            if c == code:
                out.append(code)
                break
            if c not in seen and c in courses:
                seen.add(c)
                todo += required(courses[c])
    return out


def dependents(courses: dict[str, dict]) -> dict[str, set[str]]:
    """Each course's dependents: the courses that require it, directly or through others."""
    direct: dict[str, set[str]] = {code: set() for code in courses}
    for code, c in courses.items():
        for r in required(c):
            direct.setdefault(r, set()).add(code)
    out = {}
    for code in courses:
        seen, todo = set(), list(direct[code])
        while todo:
            c = todo.pop()
            if c not in seen:
                seen.add(c)
                todo += direct.get(c, ())
        out[code] = seen
    return out


def number(d: Decimal) -> str:
    return f"{d.normalize():f}"


def credits(n: Decimal) -> str:
    return f"{number(n)} credit{'' if n == 1 else 's'}"


def either(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]


@dataclass
class Option:
    code: str
    state: str  # "take", "unknown" or "blocked"
    notes: list[str]
    waits: list[str] = field(default_factory=list)  # what in progress a course that can be taken waits on


def options(d: Data) -> list[Option]:
    passed, pending = d.passed(), d.pending()
    have = passed | pending
    credits_passed, credits_have = d.credits(passed), d.credits(have)
    student = d.degree.get("student", {})
    out = []
    for code, c in d.courses.items():
        if code in have:
            continue
        blocked, unknown, ifs = [], [], []  # ifs: courses in progress a condition holds by
        for cond in c.get("requires", []):
            if "courses" in cond:
                missing = [x for x in cond["courses"] if x not in have]
                if missing:
                    blocked.append("needs " + ", ".join(missing))
                ifs += [x for x in cond["courses"] if x in pending]
            elif "credits" in cond:
                need = Decimal(cond["credits"])
                if credits_have < need:
                    blocked.append(f"{number(credits_passed)} of {number(need)} credits passed")
                elif credits_passed < need:
                    ifs.append("the courses in progress")
            elif "other" in cond:
                unknown.append(cond["other"])
            else:
                kind = "major" if "major" in cond else "minor"
                declared = student.get(kind + "s", [])
                if not set(declared) & set(cond[kind]):
                    blocked.append(f"{either(cond[kind])} {kind} only" + ("" if declared else f" (no {kind} declared)"))
        notes = blocked or unknown
        waits = list(dict.fromkeys(ifs)) if not blocked else []
        if waits:
            notes = [f"if you pass {', '.join(waits)}"] + notes
        out.append(Option(code, "blocked" if blocked else "unknown" if unknown else "take", notes, waits))
    return out


def ranked(d: Data) -> list[tuple[Option, int]]:
    """The options and how many of the courses left each opens, directly or through others, the most first."""
    deps, passed = dependents(d.courses), d.passed()
    return sorted(((o, len(deps[o.code] - passed)) for o in options(d)), key=lambda x: (-x[1], x[0].code))


def chain(d: Data) -> list[str]:
    """The longest chain of courses not passed or in progress that ends in a core
    course, each requiring the one before: the degree takes at least as many more
    terms. The first in code order of the longest."""
    left = set(d.courses) - d.passed() - d.pending()

    @cache
    def longest(code: str) -> tuple[str, ...]:
        before = [longest(r) for r in sorted(required(d.courses[code]) & left)]
        return max(before, key=len, default=()) + (code,)

    return list(max((longest(c) for c in sorted(left) if d.courses[c].get("core")), key=len, default=()))


def cgpa(d: Data, attempts: list[Attempt]) -> tuple[Decimal, Decimal] | None:
    """The mean of the grades that count of each course (retakes), and their credits."""
    return mean(d, [(code, g) for code, grades in grades_of(attempts).items() for g in d.grades.counted(grades)])


def gpa(d: Data, attempts: list[Attempt]) -> tuple[Decimal, Decimal] | None:
    """The mean of the grades of attempts, and their credits."""
    return mean(d, [(a.code, a.grade) for a in attempts if a.grade])


def mean(d: Data, grades: list[tuple[str, str]]) -> tuple[Decimal, Decimal] | None:
    """The mean of the grades that have points, each a course's, and their credits; None without any."""
    pts, total = Decimal(0), Decimal(0)
    for code, grade in grades:
        points = d.grades.points(grade)
        if points is not None:
            cr = Decimal(d.courses[code]["credits"])
            pts += points * cr
            total += cr
    if not total:
        return None
    return (pts / total).quantize(Decimal("0.01"), ROUND_HALF_UP), total


@dataclass
class Pool:
    kind: str  # "elective pool", "major" or "minor"
    name: str
    need: Decimal
    passed: Decimal
    in_progress: Decimal


@dataclass
class TermGrades:
    term: resolve.Term
    attempts: list[Attempt]
    gpa: tuple[Decimal, Decimal] | None
    cgpa: tuple[Decimal, Decimal] | None  # after it


@dataclass
class Progress:
    need: Decimal  # the credits the degree needs
    passed: Decimal
    in_progress: Decimal
    core_left: list[str]  # core courses not passed, in progress ones included
    core_in_progress: list[str]
    pools: list[Pool]  # those of pools_followed
    chain: list[str]
    terms: list[TermGrades]
    cgpa: tuple[Decimal, Decimal] | None
    missing: list[Attempt]  # attempts of earlier terms without a grade


def pools_followed(d: Data) -> list[tuple[str, dict]]:
    """The curriculum's pools that the degree is measured against, each with its kind: each
    elective pool, then each declared major and minor, else each offered one."""
    student = d.degree.get("student", {})
    out = []
    for key, kind in (("electives", "elective pool"), ("majors", "major"), ("minors", "minor")):
        declared = student.get(key) if key != "electives" else None
        out += [(kind, p) for p in d.curriculum.get(key, []) if not declared or p["name"] in declared]
    return out


def counted_twice(d: Data) -> list[str]:
    """The courses whose credits count toward more than one of the pools followed. The majors on offer, of which one
    would be declared, count as one pool, and so do the minors."""
    student, held = d.degree.get("student", {}), {}
    for kind, p in pools_followed(d):
        offered = kind != "elective pool" and not student.get(kind + "s")
        for code in p["courses"]:
            held.setdefault(code, set()).add((kind, "" if offered else p["name"]))
    return [c for c in d.courses if len(held.get(c, ())) > 1]


def progress(d: Data) -> Progress:
    passed, pending = d.passed(), d.pending()
    core = [code for code, c in d.courses.items() if c.get("core") and code not in passed]
    pools = [
        Pool(
            kind,
            p["name"],
            Decimal(p["credits"]),
            d.credits(set(p["courses"]) & passed),
            d.credits(set(p["courses"]) & pending),
        )
        for kind, p in pools_followed(d)
    ]
    attempts = d.attempts()
    terms = [
        TermGrades(
            s,
            [a for a in attempts if a.term is s],
            gpa(d, [a for a in attempts if a.term is s]),
            cgpa(d, [a for a in attempts if a.term.number <= s.number]),
        )
        for s in d.terms
    ]
    unfinished = d.active | d.future
    return Progress(
        Decimal(d.curriculum["credits"]),
        d.credits(passed),
        d.credits(pending),
        core,
        [c for c in core if c in pending],
        pools,
        chain(d),
        terms,
        cgpa(d, attempts),
        [a for a in attempts if not a.grade and a.term.number not in unfinished],
    )


def status(d: Data) -> list[str]:
    lines = []
    titles = {"take": "Can take", "unknown": "Depends on what cannot be checked", "blocked": "Blocked"}
    opts = ranked(d)
    for state, title in titles.items():
        rows = [(o, opens) for o, opens in opts if o.state == state]
        lines.append(f"{title}:")
        for o, opens in rows:
            c = d.courses[o.code]
            lines.append(
                f"  {o.code} | {c['name']} | {credits(Decimal(c['credits']))}"
                f" | opens {opens}" + "".join(f" | {n}" for n in o.notes)
            )
        if not rows:
            lines.append("  none")

    p = progress(d)
    lines.append("Progress:")
    extra = f" ({number(p.in_progress)} in progress)" if p.in_progress else ""
    lines.append(f"  credits: {number(p.passed)} of {number(p.need)} passed{extra}")
    started = p.core_in_progress
    lines.append(
        f"  core courses left: {len(p.core_left)}" + (f", {len(started)} of them in progress" if started else "")
    )
    for pool in p.pools:
        lines.append(
            f"  {pool.kind} {pool.name}: {number(pool.passed)} of {number(pool.need)} credits passed"
            + (f" ({number(pool.in_progress)} in progress)" if pool.in_progress else "")
        )
    if p.chain:
        n = len(p.chain)
        lines.append(f"  {d.word}s left: at least {n}, for {' -> '.join(p.chain)}")
    for t in p.terms:
        if t.gpa:
            lines.append(f"  {d.grades.mean} {t.term.name}: {t.gpa[0]} ({number(t.gpa[1])} credits)")
    lines.append(
        f"  {d.grades.overall}: " + (f"{p.cgpa[0]} ({number(p.cgpa[1])} credits)" if p.cgpa else "no grades yet")
    )
    if p.missing:
        lines.append("  missing grades: " + "; ".join(f"{a.term.name} {a.code}" for a in p.missing))
    return lines


def main(argv: list[str]) -> None:
    ap = argparse.ArgumentParser(prog="compendium degree", usage=__doc__)
    ap.add_argument("command", choices=["check", "status"])
    ap.add_argument("dir", nargs="?")
    a = ap.parse_args(argv)
    data_dir = config.folder(a.dir)
    if not (data_dir / CURRICULUM).is_file():
        sys.exit(f"no {CURRICULUM} in {data_dir}: write it as the skill's references/curriculum.schema.json describes")
    d, errors = read(data_dir)
    if a.command == "check":
        print("\n".join(errors) if errors else "ok", file=sys.stderr if errors else sys.stdout)
        sys.exit(1 if errors else 0)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        sys.exit(1)
    print("\n".join(status(d)))
