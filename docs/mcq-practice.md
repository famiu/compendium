# MCQ Practice

MCQ Practice runs one multiple-choice question bank in the browser. The standalone
HTML file opens from disk and its Content-Security-Policy blocks network access.
The [Library](library.md) serves the same app with its navigation bar and trail
and allows requests to its own origin.

`bank.py` assembles the files in `src/compendium/assets/mcq-practice/`. It checks
the YAML bank against [the schema](../src/compendium/skill/references/mcq-bank.schema.json)
and additional rules before embedding it as JSON. See `references/mcq-bank.md` in
the skill for the format. The document builder (`document.py`) renders each distinct
text, including Markdown and math, to HTML. The page looks up that HTML by the
original text.

## Layout

```
page.html                 page shell: names every style and script, in order
scripts/                  the page's code (boot.js starts it)
  bank/                   reading the bank, opening it
  progress/               per-question records, saving, backup and restore
  session/                choosing questions, session state, answering, clock and keys
  screens/                study, session, session builder, results, browse
  render/rich-text.js     a text of the bank as its rendered HTML, fitted to its box
  ui/                     overlays (toasts, dialogs, menus), page head, router, prefs, help
styles/                   styles
```

The page and document reader share files in `assets/shared/`. The Library also
uses `tokens.css` for fonts, colors and sizes and `controls.css` for buttons,
fields, tabs, dialogs and other controls (see “Look” in `library.md`).
`content.css` styles code, math and tables. `content.js` fits wide content and
enlarges diagrams and tables. `near.js` positions dialogs beside their controls.
The page also loads `dates.js` and `icon.html`. Latin fonts come from `assets/fonts/`.

## How the page is put together

`page.html` holds a `{{file <path below assets/>}}` line for each style and
script, and `bank.py` replaces each with that file:

- The styles come in the order listed: the fonts, the shared tokens and
  controls, the page's own styles, and the shared content styles nested under
  `.rich` (a box of bank text) before `11-rich-text.css`. A stylesheet's
  `.woff2` files, named relative to it, are inlined as `data:` URIs.
- `code-content` loads the shared scripts. The app scripts in `code-core` run
  in one function in the listed order. Use later declarations only inside
  functions. Add each new script to `page.html` and keep top-level names unique.
  `bank.py` stops if the combined app script fails to compile, including on
  conflicting declarations.
- `{{title}}`, `{{nav}}` (the Library's bar and trail above the app, empty in a page written
  as a file; the page's own buttons go in their `.app-tools`, else beside the
  title), `{{bank-data}}`, `{{bank-html}}` (each text's HTML, by the text)
  and `{{bank-fonts}}` (the fonts that HTML needs beyond the Latin files) are
  filled per bank.

`bank.py` recognizes a page it may overwrite by its
`<script type="application/json" id="bank-data"` element.

## Saved data

`scripts/util.js` defines `PREFIX`. In `localStorage`, `mcq-studio:v3:prefs` holds
reader preferences and `mcq-studio:v3:page-<hash of the page's path>` holds
progress. Separate paths keep progress separate even when the browser shares
storage across `file:` pages. Users can back up progress to JSON and restore it.

Rebuilding at the same path preserves progress for questions with the same `id`
and answer text. Without an `id`, `scripts/bank/deck.js` hashes the question text,
set title, shared context and sorted option texts, numbering collisions. Keep
both IDs and option letters stable. Saved sessions refer to options by letter.

Changing the prefix or key derivation loses access to existing progress. Keep
`MCQ_PROGRESS` in `library/course_page.py` in sync so course pages can read it.
