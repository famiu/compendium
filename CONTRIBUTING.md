# Contributing

Small fixes can go straight to a pull request. For anything larger, check that the change is
wanted before you start: [open an issue](https://github.com/famiu/compendium/issues/new/choose)
for a bug, or [start a discussion](https://github.com/famiu/compendium/discussions) for an idea.

1. Clone the repository and run `uv sync`. [`AGENTS.md`](AGENTS.md) describes the layout and
   the rules, for people and agents alike.
2. Keep university, country and setup details out of the code and skill.
3. Run `uv run python -m unittest discover tests`, and add a test when you fix a bug.
4. Open a pull request that says what changes for students. AI-written changes are welcome
   when you have tried them yourself.

By contributing, you license your work under Compendium's [license](LICENSE), with its
[additional permissions](LICENSE-EXCEPTIONS.md).
