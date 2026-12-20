# Contributing to ATV AutoUpdate

Thanks for wanting to help. Bug reports, ideas, translations and code are all welcome.

- **Found a bug or have an idea?** Open an issue with one of the templates. Please search the existing issues first.
- **A question, or something that is not a bug?** Start a discussion.
- **Translations:** no programming needed, see [Translate the plugin](#translate-the-plugin) below.
- **Code:** please open an issue before a big change, so we agree on the direction first. Small fixes can go straight to a pull request.

## Translate the plugin

There are about 120 short texts. You need the free program [Poedit](https://poedit.net) (Windows, macOS, Linux) and no knowledge of programming or Git.

**A new language**

1. Open the [template](https://raw.githubusercontent.com/DigitGram/atv-autoupdate/main/po/ATVAutoUpdate.pot) in your browser and save it as `ATVAutoUpdate.pot`.
2. Open the file in Poedit, choose **Create new translation** and pick your language.
3. Translate the texts and save.
4. Put the `.po` file into a `.zip` file and attach it to a [new translation issue](https://github.com/DigitGram/atv-autoupdate/issues/new?template=translation.yml). If you know Git, you can send a pull request with the file as `po/<language>.po` instead.

**Correct or complete a language**

For a single text, the translation issue is enough. For more, save the file from the [`po` folder](https://github.com/DigitGram/atv-autoupdate/tree/main/po) (`de.po`, `fr.po`), change it in Poedit and send it the same way. French is an AI-drafted first version, so corrections from native speakers are especially welcome.

**Good to know**

- Keep placeholders such as `%s`, `%d` or `%(time)s` exactly as they are. The plugin fills in a number, a time or a name there. You may move them within the sentence.
- The "feed traffic light" is openATV's status for online updates: green means that updating is safe at the moment.
- Keep the texts about as short as the English ones. Long help texts are cut off on the settings page.
- You don't have to finish everything. Texts without a translation appear in English.
- Poedit writes the name and email address from its settings into the file, and the file becomes public. Change them there first if you don't want that.

**Try it on your receiver (optional)**

When you save, Poedit also creates a `.mo` file. Copy it to the receiver as `/usr/lib/enigma2/python/Plugins/Extensions/ATVAutoUpdate/locale/<language>/LC_MESSAGES/ATVAutoUpdate.mo` (for example `it` for Italian) and restart the GUI.

## Before you send a pull request

How to run the tests and build the package is in the README under "Development". In short, these must pass (CI runs the same):

```sh
python3 -m pyflakes src tests tools
python3 -m unittest discover -s tests
shellcheck build.sh install.sh po/update-pot.sh
./build.sh
```

Please test changes to `plugin.py` on a real receiver too: the tests only use stand-ins for the Enigma2 modules.

Please keep one change per pull request and write commit messages as [Conventional Commits](https://www.conventionalcommits.org/) (`fix: ...`, `feat: ...`, `docs: ...`). The release notes are written from them.

By contributing you agree that your work is published under the project's license (GPL-2.0-or-later).
