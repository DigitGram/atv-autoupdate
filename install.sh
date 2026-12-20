#!/bin/sh
# Installs the latest ATV AutoUpdate release on an openATV receiver and restarts the GUI.
# The braces make sh read everything first, so a cut-off download runs nothing.
{
	set -e
	ipk=/tmp/atv-autoupdate.ipk
	wget -qO "$ipk" https://github.com/DigitGram/atv-autoupdate/releases/latest/download/atv-autoupdate.ipk
	opkg install "$ipk"
	rm "$ipk"
	echo "Restarting the GUI ..."
	init 4
	sleep 2
	init 3
}
