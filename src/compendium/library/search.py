"""Search (/search?q=): the passages of every term's transcripts, text versions of
materials and practice material, and the names of its courses and materials.

A word matches as a whole word, in any case and with its ordinary endings; a number, only
as that number; anything with symbols, such as x^2 or O(n), as written but for spacing.
Passages that hold every word come first; when those are few, some that hold most of the
words follow, marked as such. Each word counts once, where it counts most: in the passage, its headings,
another name a reference gives its section (related.aliases) or the document's title.
While a query is being typed, its last word may be the start of one.
suggestions() gives the best passages to the search dialog (search-dialog.html). Without
words, both list files, the newest first.

When words are spread across a document, the results name that document once.
A match inside a disclosure shows its label and leaves its content closed.
A result links to the heading it is under, with a text fragment (#...:~:text=) where its
text can be pointed at; browsers that support those scroll to it and highlight it.
"""

from __future__ import annotations

import contextlib
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from urllib.parse import quote, unquote

from compendium import materials, resolve
from compendium.dates import short
from compendium.library import passages as library_passages
from compendium.library import related
from compendium.library.addresses import TermAddress
from compendium.library.courses import course_name, files, material_items
from compendium.library.passages import Passage, Section, fold
from compendium.library.teaching import plural
from compendium.library.views import esc, page

ADDRESS = "/search"
MAX_WORDS = 8
MAX_PASSAGES = 100  # passages the search page shows
SUGGESTIONS = 20
RECENT = 8  # files the dialog shows before anything is typed
FEW = 5  # fewer complete matches than this are followed by partial ones
MAX_PARTIAL = 10
SNIPPET_CHARS = 200

KINDS = {"practice": "Study", "material": "Materials", "transcript": "Notes"}
# What a word counts for where it is found, and what a passage counts more for.
IN_PASSAGE, IN_HEADING, IN_ALIAS, IN_TITLE = 8, 6, 4, 2
PHRASE, EXPLANATION, NAME = 12, 2, 24
# Words that say nothing about what is looked for, unless the query has no others.
SMALL = frozenset(
    "a an and are as at be by does for from how in is it of on or that the this to was what when where which why with".split()  # noqa: SIM905  (easier to read than a list)
)


# ---------------------------------------------------------------- words


def stem(word: str) -> str:
    """A word without its ordinary ending, so that replaces, replaced and replacing are one."""
    if len(word) < 4 or not word.isascii() or not word.isalpha():
        return word
    if word.endswith(("ies", "ied")) and len(word) > 4:
        return word[:-3] + "y"
    for ending in ("ing", "ed"):
        rest = word[: -len(ending)]
        if word.endswith(ending) and not word.endswith("eed") and len(rest) > 2 and re.search("[aeiouy]", rest):
            if rest[-1] == rest[-2] and rest[-1] not in "lsz":
                rest = rest[:-1]
            word = rest
            break
    else:
        if word.endswith(("sses", "shes", "ches", "xes", "zes")):
            word = word[:-2]
        elif word.endswith("s") and not word.endswith(("ss", "us", "is")):
            word = word[:-1]
    return word[:-1] if word.endswith("e") and len(word) > 3 else word


@dataclass(frozen=True)
class Term:
    """A word of a query and where it is in a folded text. part says that a longer word
    may go on from it."""

    word: str
    part: bool = False

    @property
    def plain(self) -> bool:
        return self.word.isalpha()

    def spans(self, text: str) -> list[tuple[int, int]]:
        pattern, need, root = matcher(self.word, self.part)
        if need not in text:
            return []
        return [m.span() for m in pattern.finditer(text) if not root or m[0] == self.word or stem(m[0]) == root]

    def within(self, text: str) -> bool:
        pattern, need, root = matcher(self.word, self.part)
        return need in text and any(not root or m[0] == self.word or stem(m[0]) == root for m in pattern.finditer(text))


@lru_cache(maxsize=512)
def matcher(word: str, part: bool) -> tuple[re.Pattern, str, str]:
    """The pattern of a term, a text it cannot do without, and the stem its matches must
    have, or "". A boundary is between letters or digits: front is found in front_index."""
    before, after = r"(?<![^\W_])", r"(?![^\W_])"
    if word.isalpha():
        root = "" if part else stem(word)
        start = word if part else root[:-1] if len(root) > 3 else root
        rest = r"[^\W\d_]*" if part or (word.isascii() and len(word) > 2) else ""
        if not rest:
            return re.compile(before + re.escape(word) + after), word, ""
        return re.compile(before + re.escape(start) + rest + after), start, root
    if re.fullmatch(r"-?\d+(\.\d+)?", word):  # 85 is not in 185, 8.85, 85.3 or 85a
        return re.compile(r"(?<![^\W_])(?<!\d\.)" + re.escape(word) + r"(?![^\W_])(?!\.\d)"), word, ""
    parts = re.findall(r"[^\W_]+|[\W_]", word)
    return (
        re.compile(
            (before if parts[0].isalnum() else "")
            + r"[\s{}]*".join(map(re.escape, parts))
            + (after if parts[-1].isalnum() else "")
        ),
        max(parts, key=lambda p: (p.isalnum(), len(p))),
        "",
    )


def terms(query: str) -> list[str]:
    """The words of a query in order, without the punctuation around them."""
    out = []
    for word in fold(library_passages.clean(query)).split():
        word = re.sub(r"'s$", "", word.strip("\"'`$,;?!").rstrip(".:"))
        while word and (
            word[0] in "([{#" or (word[-1] in ")]}" and word.count(word[-1]) > word.count("([{"[")]}".index(word[-1])]))
        ):
            word = word[1:] if word[0] in "([{#" else word[:-1]
        # A hyphen joins words that may also stand apart: 85-node, z-transform.
        joined = re.fullmatch(r"[^\W_]+(?:-[^\W_]+)+", word) and re.search(r"[^\W\d_]", word)
        out += word.split("-") if joined else [word] if word else []
    named = [w for w in out if re.search(r"\w", w)]
    return (named or out)[: 2 * MAX_WORDS]


# ---------------------------------------------------------------- passages


@dataclass
class Match:
    """A passage, or the name of a course or a material, that holds words of a query."""

    term: TermAddress
    folder: str
    kind: str  # a key of KINDS, or "course" or "file"
    title: str
    href: str  # of its document, course page or material
    score: int
    order: int  # its place in its document
    words: int  # how many of the query's words it holds
    section: Section | None = None
    passage: Passage | None = None
    at: list[tuple[int, int]] = field(default_factory=list)  # where the words are in its text
    across: bool = False
    partial: bool = False  # whether it holds only some of the words


def phrase_at(text: str, query: list[Term]) -> list[tuple[int, int]]:
    """Where the words of a query stand in text one after the other, or []."""
    if len(query) < 2:
        return []
    runs = [(a, b) for a, b in query[0].spans(text)]
    for term in query[1:]:
        ends = {b: a for a, b in runs}
        runs = [
            (ends[b], d)
            for c, d in term.spans(text)
            for b in range(max(0, c - 3), c + 1)
            if b in ends and not re.search(r"[^\W_]", text[b:c])
        ]
    return runs[:1]


def names(lib):
    """(term, course folder, kind, title, address) of each course, and of each material the Library can open."""
    for term in reversed(lib.addresses.terms):
        record = None
        if (term.folder / "Term.yaml").is_file():
            with contextlib.suppress(Exception):  # the term's pages report it
                record = resolve.load(term.folder)
        by_folder: dict[str, list] = {}
        for c in record.courses.values() if record else ():
            by_folder.setdefault(c.folder, []).append(c)
        for folder in term.keys:
            href = term.course_href(folder)
            for c in by_folder.get(folder, ()):
                yield term, folder, "course", c.name, href
            if folder not in by_folder:
                yield term, folder, "course", folder, href
            for item in material_items(lib.data, term.folder / folder):
                # The text fragment opens the group that holds the material on the course's page.
                name = " / ".join(item.dirs[1:]) or item.stem
                yield term, folder, "file", " / ".join((*item.dirs[1:], item.stem)), f"{href}#materials{fragment(name)}"


def find(lib, query: str, here: str = "", course: str = "", kind: str = "") -> list[Match]:
    """The passages and names that match a query, the best first, one for each section of a
    document. here is the address of the page
    the search is made from, whose course goes first among equals; course, the address of
    a course, and kind, a key of KINDS, leave out the rest."""
    words = terms(query)
    if not words:
        return []
    every = [Term(w) for w in words]
    counted = (
        list(dict.fromkeys(t for t in every if t.word not in SMALL))[:MAX_WORDS]
        or list(dict.fromkeys(every))[:MAX_WORDS]
    )
    found = [
        s
        for s in library_passages.load_all(lib)
        if (not course or s[0].course_href(s[1]) == course) and (not kind or KIND_OF[s[2].kind] == kind)
    ]
    listed = [
        n
        for n in names(lib)
        if (not course or n[0].course_href(n[1]) == course) and (not kind or (kind == "material" and n[2] == "file"))
    ]
    other = related.aliases(lib, found)
    best = scan(lib, found, listed, other, every, counted)
    full = [m for m in best if m.words == len(counted)]
    last = every[-1]
    if not full and last.plain and len(last.word) > 1 and not query[-1:].isspace():
        part = Term(last.word, True)
        typed = [*(t for t in counted if t != last), part]
        full = [m for m in scan(lib, found, listed, other, [*every[:-1], part], typed) if m.words == len(typed)]
    active = unquote(here)
    latest = {s.slug: n for n, s in enumerate(reversed(lib.addresses.terms))}

    def ranked(matches: list[Match], taken=frozenset()) -> list[Match]:
        # One for each section, and what can be shown before what a disclosure holds.
        chosen: dict[tuple, Match] = {}

        def rank(x):
            return (not (x.passage and x.passage.inside), x.score, -x.order)

        for m in matches:
            key = place(m)
            if key not in taken and (key not in chosen or rank(m) > rank(chosen[key])):
                chosen[key] = m
        return sorted(
            chosen.values(),
            key=lambda m: (
                -m.score,
                not active.startswith(unquote(m.term.course_href(m.folder))),
                materials.natural_key(m.title),
                latest[m.term.slug],
                m.href,
                m.order,
            ),
        )

    out = ranked(full)
    across = {m.href for m in out if m.across}
    if len(out) < FEW:
        some = [m for m in best if m.words < len(counted) and m.href not in across]
        most = max((m.words for m in some), default=0)
        rest = ranked([m for m in some if m.words == most], {place(m) for m in out})[:MAX_PARTIAL]
        for m in rest:
            m.partial = True
        out += rest
    return out


def place(m: Match) -> tuple:
    """What a result stands for: a section of a document, or a name."""
    return m.href, id(m.section) if m.section else m.title


KIND_OF = {"transcript": "transcript", "material": "material", "practice": "practice", "bank": "practice"}


def scan(
    lib, found: list[tuple], listed: list[tuple], other: dict, every: list[Term], counted: list[Term]
) -> list[Match]:
    """Each passage and name that holds a word of counted, with its score."""
    out = []
    for term, folder, source in found:
        href = lib.addresses.checked(source.rel)
        if href is None:
            continue
        kind = KIND_OF[source.kind]
        title = fold(source.title)
        in_title = [t.within(title) for t in counted]
        if any(in_title):
            phrase = phrase_at(title, every)
            out.append(
                Match(
                    term,
                    folder,
                    kind,
                    source.title,
                    href,
                    IN_TITLE * sum(in_title) + PHRASE * bool(phrase) + NAME * (named(title, every)),
                    -1,
                    sum(in_title),
                )
            )
        covered = in_title.copy()
        first = len(out)
        around: dict[int, tuple[list[bool], list[bool]]] = {}
        for n, p in enumerate(source.passages):
            section = source.sections[p.section]
            if p.section not in around:
                heads, others = fold("\n".join(section.path)), fold("\n".join(other.get((source.rel, p.section), ())))
                around[p.section] = (
                    [t.within(heads) for t in counted],
                    [t.within(others) for t in counted] if others else [],
                )
            heads, others = around[p.section]
            mine = [t.within(p.folded) for t in counted]
            for i, present in enumerate(mine):
                if present or heads[i] or (others and others[i]):
                    covered[i] = True
            if not any(mine) and not any(others):
                continue
            score = sum(
                IN_PASSAGE
                if mine[i]
                else IN_HEADING
                if heads[i]
                else IN_ALIAS
                if others and others[i]
                else IN_TITLE
                if in_title[i]
                else 0
                for i in range(len(counted))
            )
            held = sum(mine[i] or heads[i] or bool(others and others[i]) or in_title[i] for i in range(len(counted)))
            run = phrase_at(p.folded, every) if all(mine) else []
            explains = source.kind == "practice" and not section.problem and p.role != "check"
            out.append(
                Match(
                    term,
                    folder,
                    kind,
                    source.title,
                    href,
                    score + PHRASE * bool(run) + EXPLANATION * explains,
                    n,
                    held,
                    section,
                    p,
                    run or sorted(x for t in counted for x in t.spans(p.folded)),
                )
            )
        if all(covered) and not all(in_title) and not any(m.words == len(counted) for m in out[first:]):
            out.append(Match(term, folder, kind, source.title, href, 0, -1, len(counted), across=True))
    for term, folder, kind, name, href in listed:
        text = fold(library_passages.clean(name))
        held = sum(t.within(text) for t in counted)
        if held:
            out.append(
                Match(
                    term,
                    folder,
                    kind,
                    name,
                    href,
                    IN_TITLE * held + PHRASE * bool(phrase_at(text, every)) + NAME * named(text, every),
                    -1,
                    held,
                )
            )
    return out


def named(title: str, query: list[Term]) -> bool:
    """Whether a query is a whole title."""
    return terms(title) == [t.word for t in query]


def fragment(text: str) -> str:
    """The text directive that finds text on a page."""
    return ":~:text=" + quote(text, safe="").replace("-", "%2D")


def target(m: Match, document: Sequence[Passage] = ()) -> str:
    """The address of a match: its heading, then its text where the page shows that text
    as one run that is nowhere else in the document."""
    p = m.passage
    if m.section is None or p is None:
        return m.href
    anchor = f"#{m.section.anchor}" if m.section.anchor else ""
    if p.block and not p.inside:
        return f"{m.href}?passage={p.block}{anchor}"
    if (
        p.inside
        or p.role not in ("text", "caption", "row")
        or not m.at
        or (m.kind == "practice" and not m.section.anchor and m.section.title)
    ):
        return m.href + anchor
    start, end = m.at[0]
    lo = max((b for a, b in p.breaks if b <= start), default=0)
    hi = min((a for a, b in p.breaks if a >= end), default=len(p.text))
    if any(a < end and start < b for a, b in p.breaks):
        return m.href + anchor
    if hi - lo > 80:  # a few words around the match
        left, right = max(lo, start - 30), min(hi, end + 40)
        lo = lo if left == lo else p.text.find(" ", left, start) + 1 or start
        hi = hi if right == hi else max(p.text.rfind(" ", end, right), end)
    text = p.text[lo:hi].strip()
    if len(text) < 8 or sum(text in q.text for q in document) > 1:
        return m.href + anchor
    return m.href + (anchor or "#") + fragment(text)


def excerpt(m: Match) -> list[list]:
    """Up to SNIPPET_CHARS of a match's text around its words, as [text, whether it is
    one of the words] runs."""
    p = m.passage
    if p is None or p.inside or p.role == "heading":
        return []
    text, first = p.text, m.at[0][0] if m.at else 0
    lo = 0 if len(text) <= SNIPPET_CHARS else max(0, min(first - SNIPPET_CHARS // 3, len(text) - SNIPPET_CHARS))
    hi = min(len(text), lo + SNIPPET_CHARS)
    if lo:
        lo = text.find(" ", lo, first) + 1 or lo
    if hi < len(text):
        hi = max(text.rfind(" ", lo, hi), m.at[0][1] if m.at and m.at[0][1] <= hi else lo) or hi
    out, at = ([["…", False]] if lo else []), lo
    for a, b in m.at:
        if a < at or b > hi:
            continue
        out += [[text[at:a], False], [text[a:b], True]]
        at = b
    out.append([text[at:hi] + ("…" if hi < len(text) else ""), False])
    return [x for x in out if x[0]]


def described(lib, matches: list[Match]) -> list[dict]:
    """Matches as the dialog and the search page show them."""
    courses: dict[tuple[str, str], str] = {}
    out = []
    for m in matches:
        key = (m.term.slug, m.folder)
        if key not in courses:
            courses[key] = course_name(lib, m.term, m.folder)
        document = []
        if m.passage:
            rel = lib.addresses.place(unquote(m.href)).rel
            source = library_passages.load(lib, rel, m.kind)
            document = source.passages if source else []
        section = " › ".join(m.section.path) if m.section else "Across sections" if m.across else ""
        where = [m.title] * bool(section) + (
            [m.term.name, "Course"]
            if m.kind == "course"
            else [courses[key], m.term.name, KINDS["material" if m.kind == "file" else m.kind]]
        )
        out.append(
            {
                "title": section or m.title,
                "where": " · ".join(where),
                "url": target(m, document),
                "snippet": excerpt(m),
                "inside": m.passage.inside if m.passage else "",
                "partial": m.partial,
            }
        )
    return out


def recent(lib, course: str = "", kind: str = "") -> list[dict]:
    """The files of a course and kind, the newest first, as described() gives matches."""
    found = [
        f
        for f in files(lib, lib.addresses.terms)
        if (not course or f.course.href == course) and (not kind or f.kind == kind)
    ]
    return [
        {
            "title": f.title,
            "where": f"{f.course.name} · {KINDS[f.kind]} · {short(f.date)}",
            "url": f.href,
            "snippet": [],
            "inside": "",
            "partial": False,
        }
        for f in sorted(found, key=lambda f: f.date, reverse=True)
    ]


def suggestions(lib, query: str, here: str = "") -> dict:
    """The best matches of a query, for the search dialog:
    {"query", "total", "more", "results": [{"title", "where", "url", "snippet": [[text, marked], ...],
    "inside", "partial"}]}.
    total is how many results there are and more the address of all of them. inside is the
    label of the closed disclosure that holds the match, whose text is not given; partial
    says that a result holds only some of the words, and those come last. here is as for
    find(). Without words, the results are the newest files."""
    query = query.strip("\r\n\t")[:400]
    if not query.strip():
        return {"query": "", "total": 0, "more": ADDRESS, "results": recent(lib)[:RECENT]}
    matches = find(lib, query, here)
    return {
        "query": query,
        "total": len(matches),
        "more": f"{ADDRESS}?q={quote(query.strip(), safe='')}",
        "results": described(lib, matches[:SUGGESTIONS]),
    }


# ---------------------------------------------------------------- page


def filters(lib, course: str, kind: str) -> str:
    """The menus of the search form: a course, the latest term's first, and a kind of source."""

    def option(value, name, chosen):
        return f'<option value="{esc(value)}"{" selected" if value == chosen else ""}>{esc(name)}</option>'

    groups: dict[str, list[str]] = {}
    seen = set()
    for term, _, what, name, href in names(lib):
        if what == "course" and href not in seen:
            seen.add(href)
            groups.setdefault(term.name, []).append(option(href, name, course))
    return (
        '<select class="input" data-picker="find" name="course" aria-label="Course"><option value="">All courses</option>'
        + "".join(f'<optgroup label="{esc(term)}">{"".join(options)}</optgroup>' for term, options in groups.items())
        + '</select><select class="input" data-picker name="kind" aria-label="Kind"><option value="">Everything</option>'
        + "".join(option(k, name, kind) for k, name in KINDS.items())
        + "</select>"
    )


def passage_row(d: dict) -> str:
    text = "".join(f"<mark>{esc(t)}</mark>" if on else esc(t) for t, on in d["snippet"])
    if d["inside"]:
        text = f"Inside {esc(d['inside'].lower())}"
    line = f'<p class="hit-line">{text}</p>' if text else ""
    return (
        f'<li><a class="hit passage" href="{esc(d["url"])}"><span class="hit-title">{esc(d["title"])}</span>'
        f'<span class="hit-where">{esc(d["where"])}</span>{line}</a></li>'
    )


def search_page(lib, query: str, course: str = "", kind: str = "") -> str:
    """The search page. course (the address of a course) and kind (a key of KINDS) are
    what its menus choose."""
    query = query.strip()[:400]
    kind = kind if kind in KINDS else ""
    form = (
        f'<form class="search-form" action="{ADDRESS}" method="get" role="search">'
        f'<input type="search" class="input" name="q" value="{esc(query)}" placeholder="Words to find" aria-label="Words to find"'
        + ("" if query else " autofocus")
        + f'>{filters(lib, course, kind)}<button type="submit" class="btn btn-primary">Search</button></form>'
    )
    head = '<header class="head"><h1>Search</h1></header>'
    if not query:
        some = recent(lib, course, kind)[:MAX_PASSAGES]
        rows = (
            f'<h2 class="label">Recent</h2><ol class="hits">{"".join(map(passage_row, some))}</ol>'
            if some
            else '<p class="empty">No recent files.</p>'
        )
        return page(lib, "Search", head + form + rows, "search")
    matches = find(lib, query, course=course, kind=kind)
    results = ""
    full = [m for m in matches if not m.partial]

    def rows(some):
        return f'<ol class="hits">{"".join(map(passage_row, described(lib, some)))}</ol>'

    if full:
        count = plural(len(full), "passage") + (f", the first {MAX_PASSAGES} shown" if len(full) > MAX_PASSAGES else "")
        results = f'<h2 class="label">Passages</h2><p class="search-count">{esc(count)} for “{esc(query)}”</p>{rows(full[:MAX_PASSAGES])}'
    if len(full) < len(matches):
        results += f'<h2 class="label">Partial matches</h2>{rows(matches[len(full) :])}'
    if not results:
        results = f'<p class="empty">No passage matches all the words in “{esc(query)}”.</p>'
    return page(lib, f"{query} · Search", head + form + results, "search")
