# ATV AutoUpdate

An Enigma2 plugin for openATV that installs online updates on a schedule, unattended.

Made for a box you set up once, for example at your parents' place, and then forget.

![The settings page of ATV AutoUpdate](docs/screenshots/settings.png)

## What it does

- Runs on the days and at the time you choose: every day, Monday to Friday, the weekend, or any days you tick yourself.
- Checks the openATV feed traffic light first and only updates when it is green.
- Only starts while the receiver is in standby, with no recording, channel-switch, shutdown or restart timer due soon, nobody streaming and no background jobs. "Soon" is 45 minutes, or twice the longest of the last five updates if that is more, so slow internet lines get more time.
- Follows the rules of openATV's own online update: BusyBox and, depending on the software manager options, also settings files, drivers, softcams, picons, boot logo and spinner are held back. BusyBox is installed during the next restart, as openATV does it. With more than openATV's update limit (200 packages) it installs nothing, because openATV recommends an online flash in that case.
- If it has to wait, it keeps trying within a time window (1 to 6 hours). It asks the traffic light again every 30 minutes.
- While it runs, openATV lists it as a background job and asks before you switch the receiver off or reboot it.
- Restarts the receiver after an update and puts it straight back into standby.
- Optional: wakes the receiver from deep standby, updates, and switches it off again.
- Leaves the TV and the AV receiver alone: openATV normally switches them on over HDMI-CEC after every restart, and the plugin skips that for its own restarts and wakeups. When it switches the receiver back to deep standby, it does not switch them off either. When you switch the receiver on yourself, they come on as usual.
- If an update fails or is interrupted (for example by a power cut), or there has been no successful update for four weeks, it shows a short message on the TV the next time someone switches the receiver on. Problems are not reported anywhere else.
- Test mode: checks everything but installs nothing.

It keeps the installed openATV version up to date. To upgrade to a new version, such as 7.6 to 8.0, you still have to flash it yourself.

## Install

Download `enigma2-plugin-extensions-atvautoupdate_<version>_all.ipk` from the [latest release](https://github.com/DigitGram/atv-autoupdate/releases/latest). There is one package for all receiver models, because it contains no compiled code. It is tested with openATV 7.6 and 8.0.1.

**With a USB stick, no terminal needed:**

1. Copy the `.ipk` file onto a USB stick and plug it into the receiver.
2. Open **File Commander** in the **Plugin Browser**, go to the USB stick, select the `.ipk` file, press **OK** and choose to install the package.
3. The plugin starts right away and asks whether to open its settings. No restart is needed. After an update of the plugin it asks to restart the GUI instead.

**Over SSH:**

```sh
scp enigma2-plugin-extensions-atvautoupdate_*_all.ipk root@<box>:/tmp/
ssh root@<box> 'opkg install /tmp/enigma2-plugin-extensions-atvautoupdate_*_all.ipk && init 4 && sleep 2 && init 3'
```

The last command restarts the GUI so Enigma2 loads the plugin.

**Set it up:** open **ATV AutoUpdate** in the **Plugin Browser** and switch on **Automatic updates**. The defaults suit most boxes: every day at 03:00, a time window of 3 hours, restart in standby after updates, and a message on the TV if something goes wrong. Save with the green button. If the receiver is usually switched off completely (deep standby) rather than in standby, also switch on **Wake from deep standby for updates**.

**Build it yourself** instead: `./build.sh` writes the package to `dist/` (needs `msgfmt` from gettext).

**Remove it** in the Plugin Browser or with `opkg remove enigma2-plugin-extensions-atvautoupdate`. This also deletes its settings, log and status file. An update of the plugin keeps them.

### Verify the download

Every release has a file `SHA256SUMS` with the checksum of the `.ipk`, and `SHA256SUMS.asc`, its GPG signature. The signing
key belongs to `digitgram@proton.me`, fingerprint `E7AA EB31 A4DE CF99 B314 7E1D FAAB 30B5 FD49 0E93`. Download the
`.ipk` into a folder, then:

```sh
curl -fsSL https://github.com/DigitGram.gpg | gpg --import
curl -fsSLO https://github.com/DigitGram/atv-autoupdate/releases/latest/download/SHA256SUMS
curl -fsSLO https://github.com/DigitGram/atv-autoupdate/releases/latest/download/SHA256SUMS.asc
gpg --verify SHA256SUMS.asc SHA256SUMS
sha256sum -c --ignore-missing SHA256SUMS
```

Trust the file only if gpg reports a good signature, the fingerprint matches the one above and `sha256sum` says `OK`.

## Look and languages

The settings page is openATV's own setup screen, so it follows the active skin. The plugin speaks English, German and French and follows the receiver's language.

**Your language is missing?** You can translate the plugin without any programming: [this short guide](CONTRIBUTING.md#translate-the-plugin) shows how.

For developers: after changing texts in `src/ATVAutoUpdate/plugin.py` or `setup.xml`, run `po/update-pot.sh` and translate the new entries in `po/<language>.po` (by hand, or with `tools/fill_po.py` and a JSON table). `build.sh` compiles every `.po` file in `po/`.

The log (blue button **More > Show log**) opens with a short overview: one entry per night with the result in color, the new openATV build and the time of the restart. The yellow button switches to the full log, grouped by run with the newest run first. Both use the skin's console layout.

![The log, newest run first](docs/screenshots/log.png)

The icons (100x40 for HD skins, 150x60 for Full HD skins) are drawn by `tools/make_icon.py` (Pillow, DejaVu fonts).

## Files on the box

| File | Purpose |
| --- | --- |
| `/etc/enigma2/atvautoupdate.log` | Log of every run, trimmed to the last 1000 lines |
| `/etc/enigma2/atvautoupdate.state` | Last run, result and a pending problem message |
| `/etc/enigma2/atvautoupdate.reboot` | Exists only during the restart after an update |
| `/etc/enigma2/atvautoupdate.installing` | Exists only while opkg installs; left behind means the update was interrupted |

## Development

`src/ATVAutoUpdate/schedule.py`, `history.py` and `runner.py` have no Enigma2 imports and are tested locally. `plugin.py` is tested against small stand-ins for the Enigma2 modules it uses (see `tests/test_plugin.py`). The real test is on a receiver.

```sh
python3 -m pyflakes src tests tools
python3 -m unittest discover -s tests
shellcheck build.sh po/update-pot.sh
./build.sh
```

CI runs the same on every push and attaches the `.ipk` to each published release. How to contribute is in [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Copyright (C) 2026 DigitGram. ATV AutoUpdate is free software: you can redistribute it and/or
modify it under the terms of the [GNU General Public License](LICENSE) as published by the
Free Software Foundation, either version 2 of the License, or (at your option) any later
version. It comes without any warranty. The icons are part of the project and under the same license.
