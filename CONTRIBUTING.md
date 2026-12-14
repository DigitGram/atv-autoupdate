# Contributing to ATV AutoUpdate

Thanks for wanting to help. Bug reports, ideas, translations and code are all welcome.

- **Found a bug or have an idea?** Open an issue with one of the templates. Please search the existing issues first.
- **A question, or something that is not a bug?** Start a discussion.
- **Translations:** use the "Translation fix" issue template, or send the changed `po/*.po` file. French is an AI-drafted first version, so corrections from native speakers are especially welcome. How to add or update a language is in the README under "Look and languages".
- **Code:** please open an issue before a big change, so we agree on the direction first. Small fixes can go straight to a pull request.

## Before you send a pull request

How to run the tests and build the package is in the README under "Development". In short, these must pass (CI runs the same):

```sh
python3 -m pyflakes src tests tools
python3 -m unittest discover -s tests
shellcheck build.sh po/update-pot.sh
./build.sh
```

Please test changes to `plugin.py` on a real receiver too: the tests only use stand-ins for the Enigma2 modules.

Please keep one change per pull request and write commit messages as [Conventional Commits](https://www.conventionalcommits.org/) (`fix: ...`, `feat: ...`, `docs: ...`). The release notes are generated from them.

By contributing you agree that your work is published under the project's license (GPL-2.0-or-later).
