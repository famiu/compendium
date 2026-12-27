# Contributing to Compendium

Thanks for thinking about making a pull request. Compendium is for university students who
want their notes, slides and deadlines handled for them. A change that makes that work better
for even one more kind of student is very welcome.

Small fixes can go straight to a pull request. For anything larger, please start a
[discussion](https://github.com/famiu/compendium/discussions) or open an
[issue](https://github.com/famiu/compendium/issues/new/choose) first, so your time isn't spent
on something that doesn't fit. Changing the format of students' files also needs a maintainer's
approval first.

## Development

Compendium uses [uv](https://docs.astral.sh/uv/).

```sh
uv sync                                    # install the dependencies
uv run compendium                          # run your copy
uv run python -m unittest discover tests   # run the tests
uv run ruff check --fix                    # lint
uv run ruff format                         # format
uv run ty check                            # check types
```

Compendium has to work for any university, and on Linux, macOS and Windows. The code calls the
site the Library, and [`docs/library.md`](docs/library.md) explains how it fits together.

## Pull requests

Say what changes for students, and add screenshots if you changed the UI. Bug fixes should come
with a test. You're welcome to use an AI agent, as long as you've tried the change yourself.

## License

By contributing, you license your work under Compendium's [license](LICENSE), with its
[additional permissions](LICENSE-EXCEPTIONS.md).
