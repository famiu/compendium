# Contributing to Compendium

Thanks for taking an interest in Compendium! It exists so that university students can hand
their notes, slides and deadlines to an AI agent and spend their time on studying instead.
If you want to help with that, whether by fixing a typo or by building something new, you're
very welcome here.

Compendium is in alpha and has one maintainer, so things are still moving and replies can
take a little while. None of what follows is meant as red tape. It's here so your work lands
smoothly, and where it doesn't cover your case, go with your own judgement.

## Talking it over first

Small fixes can go straight to a pull request: a typo, a broken link, a bug whose fix is
obvious. There's no need to ask first.

For anything larger, please talk it over before you start, so that you don't spend an evening
on something that turns out not to fit. Bring ideas to
[Discussions](https://github.com/famiu/compendium/discussions), and report bugs in an
[issue](https://github.com/famiu/compendium/issues/new/choose).

One kind of change always needs a maintainer's approval before you write it, however small it
is: changing the format of students' files. Ask in an
[issue](https://github.com/famiu/compendium/issues/new/choose) or a
[discussion](https://github.com/famiu/compendium/discussions) and wait for a yes.

## Getting the code running

You need [uv](https://docs.astral.sh/uv/). Clone the repository and let uv install everything:

```sh
git clone https://github.com/famiu/compendium
cd compendium
uv sync
```

`uv run compendium` then runs the command from your clone.

## Finding your way around

Please spend some time reading the code around your change before you make it.

The site students open in their browser is called the Library in the code.
[`docs/library.md`](docs/library.md) explains how it fits together.

## Checking your change

Compendium is for students at any university, on Linux, macOS or Windows, and a change has to
work for all of them.

You're welcome to write yours with an AI agent. Much of Compendium was written that way.
Whoever or whatever writes it, try it yourself before you open the pull request. Then run the
tests, and lint and format the Python code:

```sh
uv run python -m unittest discover tests
uv run ruff check --fix
uv run ruff format
```

If you fix a bug, add a test that fails without your fix.

## Opening the pull request

Start the description with what changes for students: what they'll see or be able to do, or
what stops going wrong. That's the first thing a reviewer needs to know.

If your change affects what students see, please add screenshots so it's easier to review.

## License

By contributing, you license your work under Compendium's [license](LICENSE), with its
[additional permissions](LICENSE-EXCEPTIONS.md).
