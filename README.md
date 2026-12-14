# ATV AutoUpdate

An Enigma2 plugin for openATV that installs online updates on a schedule, without anyone at the receiver.

Made for a box you set up once, for example at your parents' place, and then forget.

## What it does

- Runs on the days and at the time you choose: every day, Monday to Friday, the weekend, or any days you tick yourself.
- Checks the openATV feed traffic light first and only updates when it is green.
- Only starts while the receiver is in standby, with no recording or channel-switch timer due soon, nobody streaming and no background jobs. "Soon" is 45 minutes, or twice the longest of the last five updates if that is more, so slow internet lines get more time.
- Follows the rules of openATV's own online update: BusyBox and, depending on the software manager settings, settings, drivers, softcams, picons, boot logo and spinner are held back. BusyBox is installed during the next restart, as openATV does it. With more than openATV's update limit (200 packages) it installs nothing, because openATV recommends an online flash then.
- If it has to wait, it keeps trying within a time window (1 to 6 hours). It asks the traffic light again every 30 minutes.
- Restarts the receiver after an update and puts it straight back into standby.
- Optional: wakes the receiver from deep standby, updates, and switches it off again.
- Shows a short message on the TV the next time someone switches the receiver on when an update failed, was interrupted (for example by a power cut) or when there has been no successful update for four weeks. Problems are not reported anywhere else.
- Test mode: checks everything but installs nothing.

What it does not do: move to a new openATV release (for example 7.5 to 7.6). That needs a new image flash and is out of scope.

## Install

```sh
./build.sh
scp dist/enigma2-plugin-extensions-atvautoupdate_*_all.ipk root@<box>:/tmp/
ssh root@<box> 'opkg install /tmp/enigma2-plugin-extensions-atvautoupdate_*_all.ipk && init 4 && sleep 2 && init 3'
```

The last command restarts the GUI so Enigma2 loads the plugin. You find it under Plugins as "ATV AutoUpdate".

## Look and languages

The settings page is openATV's own setup screen, so it follows the active skin. The plugin speaks English, German and French and follows the receiver's language.

To change texts or add a language, edit `src/ATVAutoUpdate/plugin.py` or `setup.xml`, run `po/update-pot.sh` and translate the new entries in `po/<language>.po` (by hand, or with `tools/fill_po.py` and a JSON table). `build.sh` compiles them.

The log opens in the skin's console layout, grouped by run with the newest run first.

The icons (100x40 for HD skins, 150x60 for Full HD skins) are drawn by `tools/make_icon.py` (Pillow, DejaVu fonts).

## Files on the box

| File | Purpose |
| --- | --- |
| `/etc/enigma2/atvautoupdate.log` | Log of every run, trimmed to the last 1000 lines |
| `/etc/enigma2/atvautoupdate.state` | Last run, result and a pending problem message |
| `/etc/enigma2/atvautoupdate.reboot` | Exists only during the restart after an update |
| `/etc/enigma2/atvautoupdate.installing` | Exists only while opkg installs; left behind means the update was interrupted |

## Development

`src/ATVAutoUpdate/schedule.py` and `runner.py` have no Enigma2 imports and are tested locally:

```sh
python3 -m unittest discover -s tests
```

`plugin.py` is tested against small stand-ins for the Enigma2 modules it uses (see `tests/test_plugin.py`). The real test is on a receiver.

## License

Copyright (C) 2026 DigitGram. ATV AutoUpdate is free software: you can redistribute it and/or
modify it under the terms of the [GNU General Public License](LICENSE) as published by the
Free Software Foundation, either version 2 of the License, or (at your option) any later
version. It comes without any warranty. The icons are part of the project and under the same license.
