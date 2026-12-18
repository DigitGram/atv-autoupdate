#!/bin/sh
# Builds dist/enigma2-plugin-extensions-atv-autoupdate_<version>_all.ipk
# Install on the box with: opkg install /tmp/<file>.ipk
set -eu

cd "$(dirname "$0")"
VERSION=$(sed -n 's/^VERSION = "\(.*\)"/\1/p' src/ATVAutoUpdate/plugin.py)
PACKAGE=enigma2-plugin-extensions-atv-autoupdate
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

TARGET="$WORK/data/usr/lib/enigma2/python/Plugins/Extensions/ATVAutoUpdate"
mkdir -p "$TARGET" "$WORK/control" dist
cp src/ATVAutoUpdate/*.py src/ATVAutoUpdate/setup.xml src/ATVAutoUpdate/*.png "$TARGET/"
for po in po/*.po; do
	lang=$(basename "$po" .po)
	mkdir -p "$TARGET/locale/$lang/LC_MESSAGES"
	msgfmt -c -o "$TARGET/locale/$lang/LC_MESSAGES/ATVAutoUpdate.mo" "$po"
done

cat > "$WORK/control/control" <<EOF
Package: $PACKAGE
Version: $VERSION
Description: Automatic online updates for openATV on a schedule
Section: extra
Priority: optional
Maintainer: DigitGram
Architecture: all
Depends: enigma2
License: GPL-2.0-or-later
EOF

# The box compiles the .py files into .pyc next to them. opkg does not know those files, and
# openATV still loads a plugin from plugin.pyc alone, so remove them with the package.
cat > "$WORK/control/postrm" <<'SCRIPT'
#!/bin/sh
DIR=/usr/lib/enigma2/python/Plugins/Extensions/ATVAutoUpdate
rm -rf "$DIR"/*.pyc "$DIR/__pycache__"
rmdir "$DIR" 2>/dev/null
if [ "$1" = remove ]; then  # Not on an upgrade, where opkg passes "upgrade <version>".
	rm -f /etc/enigma2/atv-autoupdate.*
	sed -i '/^config\.plugins\.atvautoupdate\./d' /etc/enigma2/settings
fi
exit 0
SCRIPT
chmod 755 "$WORK/control/postrm"

echo "2.0" > "$WORK/debian-binary"
tar --owner=0 --group=0 --numeric-owner -czf "$WORK/control.tar.gz" -C "$WORK/control" .
tar --owner=0 --group=0 --numeric-owner --mode=go-w -czf "$WORK/data.tar.gz" -C "$WORK/data" .
OUT="dist/${PACKAGE}_${VERSION}_all.ipk"
rm -f "$OUT"
(cd "$WORK" && ar rc package.ipk debian-binary control.tar.gz data.tar.gz)
mv "$WORK/package.ipk" "$OUT"
echo "$OUT"
