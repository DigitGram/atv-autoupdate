from gettext import bindtextdomain, dgettext, dngettext, gettext

from Tools.Directories import SCOPE_PLUGINS, resolveFilename

PluginLanguageDomain = "ATVAutoUpdate"
PluginLanguagePath = "Extensions/ATVAutoUpdate/locale"
bindtextdomain(PluginLanguageDomain, resolveFilename(SCOPE_PLUGINS, PluginLanguagePath))


def _(text):
	translated = dgettext(PluginLanguageDomain, text)
	return gettext(text) if translated == text else translated


def ngettext(singular, plural, count):
	return dngettext(PluginLanguageDomain, singular, plural, count)


def N_(text):
	"""Marks text for translation where it is defined; _() translates it where it is shown."""
	return text
