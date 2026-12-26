# MCQ banks

An MCQ bank is a YAML file. Building it produces an HTML page that opens the bank in MCQ Practice and saves progress in the browser. Follow `SKILL.md` for question content and wording.

## Format

Banks follow `<skill>/references/mcq-bank.schema.json` (format version 2). Read it before writing a bank.

```yaml
version: 2
title: "Data Structures: Midterm revision"
subtitle: "CS201, lectures 2030-02-04 to 2030-03-11"
sections:
  - title: "Linked lists"
    questions:
      - id: ll-insert-head
        question: "What is the time complexity of inserting at the head of a singly linked list?"
        answer: "$O(1)$"
        wrong: ["$O(n)$", "$O(\\log n)$", "$O(n^2)$"]
        why: "Only the head pointer and the new node's next pointer change."
        source: "2030-02-11 notes"
      - id: ll-both
        question: "Which of these can a doubly linked list do in $O(1)$ given a node pointer?"
        options: ["Delete that node", "Insert after that node", "Both"]
        answer: "Both"
        shuffle: false
      - title: "Trace"
        context: "Some code or data the questions share"
        questions:
          - { id: tr-1, question: "...", answer: "...", wrong: ["..."] }
          - { id: tr-2, question: "...", answer: "...", wrong: ["..."] }
```

- Prefer `answer` + `wrong` (options can be shuffled). Use `options` with `shuffle: false` only when the order matters, as with "Both A and B".
- The app can shuffle questions and shows each on its own, so a question outside a set must make sense alone: never write "the same code", "the array above" or "question 3". Put questions that share code, data or a scenario in a set, with the shared material in `context` and each question asking only its own part.
- Cite the lecture date or material in `source`. Put everything needed to answer in the question or `context`.
- Give every question a short, unique `id`, so progress survives later rewording. When editing a bank, keep each existing question's `id`; a question with a new `id` starts with no progress.
- Give every question a `why`; add a per-option `why` where a distractor reflects a specific misconception.
- Text is Markdown as in `<skill>/references/document-format.md`, built into the page as a document is: `inline code`, fenced code blocks, **bold**, lists, tables, and `$...$` or display math. A line break in the text is kept. There is no italic: `*text*` and `_text_` show as written, as does an HTML tag. Quote YAML strings that contain `:`, `#`, or start with a special character, and double backslashes inside double-quoted strings.
- One section per topic or lecture, so users can select topics or lectures separately.

## Validate and build

Run `compendium bank build <name>.yaml <page>` and fix every problem it reports. It checks the schema and four rules the schema cannot express, reports math that does not render, and rejects questions that refer to other questions or point to the course material. Its wording checks catch common phrasings only; reread each question against the rules above. Once the bank has no problems, it writes the page `<page>`. (`compendium bank check <name>.yaml` runs the same checks without writing a page.)

`<page>` is as "Practice material" in `SKILL.md` says. The YAML is the master and a page is built from it: never edit a page, and rebuild after every change to the bank.

Progress is kept per address of the page: on the site that is the bank's path, and for a page opened from a file it is the page's path. A changed bank therefore keeps progress for every question whose `id` and answer are unchanged, and a bank or page that is moved or renamed starts with no progress. Report where the bank is (its address on the site, or the page's path) and the number of questions per section.
