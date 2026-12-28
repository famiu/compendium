# Contributing to Compendium

Thanks for thinking about making a pull request. Compendium is for university students who
want their notes, slides and deadlines handled for them. A change that makes that work better
for even one more kind of student is very welcome.

## Before you start

Small fixes can go straight to a pull request. Typos, a broken link and an obvious bug all
count.

For anything larger, please talk it over first so your time isn't spent on something that
doesn't fit. Ideas go in [Discussions](https://github.com/famiu/compendium/discussions). Bugs
go in an [issue](https://github.com/famiu/compendium/issues/new/choose).

## Getting set up

Clone the repository and run `uv sync`:

```sh
git clone https://github.com/famiu/compendium
cd compendium
uv sync
```

If you're working on the site, which the code calls the Library,
[`docs/library.md`](docs/library.md) explains how it fits together.

The rule that matters most is that Compendium works for any university. Keep university,
country and setup details out of the code and the skill. A student's own facts and
preferences belong in their compendium folder.

Compendium runs on Linux, macOS and Windows, so a change has to work on all three.

If your change requires changing the format of students' files, please open an
[issue](https://github.com/famiu/compendium/issues/new/choose) or a
[discussion](https://github.com/famiu/compendium/discussions) first to get a maintainer's
approval. The files students already have may stop working.

## Making the change

Run the tests with:

```sh
uv run python -m unittest discover tests
```

If you fix a bug, add a test that fails without your fix.

Lint and format Python code with:

```sh
uv run ruff check --fix
uv run ruff format
```

You're welcome to write your change with an AI agent. Much of Compendium was written that
way. Point your agent at [`AGENTS.md`](AGENTS.md), which has its instructions, and try the
change yourself before you open the pull request.

## Opening the pull request

Say what changes for students: what they'll see or be able to do, or what stops going wrong.
That's what a reviewer needs first.

If your change modifies the UI in some way, please add screenshots of it so we can review it
more easily.

## License

By contributing, you license your work under Compendium's [license](LICENSE), with its
[additional permissions](LICENSE-EXCEPTIONS.md).
