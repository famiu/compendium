# Contributing

[Open an issue](https://github.com/famiu/compendium/issues/new/choose) to report a
problem, and include your agent and operating system. For ideas and questions,
[start a discussion](https://github.com/famiu/compendium/discussions). Both are public, so
leave out private details, including your name, ID, grades and course files.

An idea becomes an issue once it's agreed on. For changes larger than a small fix, start
from one of those issues, or a discussion if there isn't one.

1. Clone the repository and run `uv sync`. [`AGENTS.md`](AGENTS.md) describes the layout and
   the rules, for people and agents alike.
2. Keep university, country and setup details out of the code and skill.
3. Run `uv run python -m unittest discover tests`, and add a test when you fix a bug.
4. Open a pull request that says what changes for students. AI-written changes are welcome
   when you have tried them yourself.

By contributing, you license your work under Compendium's [license](LICENSE), with its
[additional permissions](LICENSE-EXCEPTIONS.md).
