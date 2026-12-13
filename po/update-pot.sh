#!/bin/sh
# Rebuilds po/ATVAutoUpdate.pot from plugin.py and setup.xml, then merges it into every po/*.po.
set -eu
cd "$(dirname "$0")/.."
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
# setup.xml texts are translated by openATV's Setup screen; turn them into N_() calls for xgettext.
python3 -I - src/ATVAutoUpdate/setup.xml > "$TMP/setup_strings.py" <<'PY'
import sys
from xml.etree.ElementTree import parse
for element in parse(sys.argv[1]).iter():
	for key in ("title", "text", "description"):
		if element.get(key):
			print(f"N_({element.get(key)!r})")
PY
xgettext -L Python --from-code=UTF-8 -k_ -kN_ -kngettext:1,2 --no-wrap --no-location \
	--package-name=ATVAutoUpdate -o po/ATVAutoUpdate.pot src/ATVAutoUpdate/plugin.py "$TMP/setup_strings.py"
for po in po/*.po; do
	msgmerge -q --no-wrap --no-location --no-fuzzy-matching -U --backup=none "$po" po/ATVAutoUpdate.pot
	msgattrib --no-obsolete --no-wrap -o "$po" "$po"
done
