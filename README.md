<p align="center">
  <img src="docs/media/banner.png" width="100%" alt="ATV AutoUpdate: the settings page and the log of the last nights on an openATV receiver">
</p>

<h1 align="center">ATV AutoUpdate</h1>

<p align="center">
  <b>Set it up once. Stay current.</b> Unattended online updates for openATV receivers,<br>
  only when the feed traffic light is green and the receiver is in standby.
</p>

<p align="center">
  <a href="https://github.com/DigitGram/atv-autoupdate/actions/workflows/test.yml"><img src="https://github.com/DigitGram/atv-autoupdate/actions/workflows/test.yml/badge.svg" alt="Tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--2.0--or--later-blue" alt="License: GPL-2.0-or-later"></a>
  <a href="https://github.com/DigitGram/atv-autoupdate/releases/latest"><img src="https://img.shields.io/github/v/release/DigitGram/atv-autoupdate" alt="Latest release"></a>
</p>

<p align="center">
  <b>English</b> | <a href="README.de.md">Deutsch</a>
</p>

<p align="center">
  <a href="#install"><b>Install</b></a> |
  <a href="#safe-by-design">Safety</a> |
  <a href="#by-hand-or-automatically">By hand or automatically</a> |
  <a href="#verify-the-download">Verify the download</a> |
  <a href="https://digitgram.github.io/atv-autoupdate/">Website</a>
</p>

Some receivers never get updated: the one at your parents' place, the one in the holiday home, the second box
nobody thinks about. Months later there are hundreds of packages waiting, and openATV rightly advises against
installing that many online. ATV AutoUpdate installs them in small steps, at night, while nobody is watching.

It uses openATV's own feeds, traffic light and update rules, and it would rather skip a night than take a risk.

## Why use it

- **Small steps.** Fixes arrive soon after openATV publishes them, not as one huge update a year later.
- **Nobody has to do anything.** No remote control, no SSH, no phone calls.
- **Nobody is disturbed.** It only works in standby, and the TV and the AV receiver stay off.
- **You can see what happened.** A short overview shows each night at a glance; the full log lists every package.
- **You hear about problems.** A failed or interrupted update shows up as a message on the TV, and so does anything the self-check finds afterwards.

## Safe by design

Before it installs anything on its own, **all** of this has to be true:

| Check | If not |
| --- | --- |
| The openATV feed traffic light is green | Waits and asks again |
| The receiver is in standby | Waits |
| No recording is running, and no recording or channel-switch timer is due soon | Waits |
| No shutdown or restart timer is due soon | Waits |
| Nobody is streaming from the receiver, and no background job is running | Waits |
| The package list of the main feed could be loaded | Tries again later |
| No more updates are waiting than openATV's limit for online updates | Installs nothing and tells you |
| Enough flash memory is free | Installs nothing and tells you |
| Every package has been downloaded | Installs nothing and tries again later |

"Soon" means 45 minutes, or twice the longest recent update if that is more, so slow lines get more time.
Waiting lasts until the end of the time window you set (1, 2, 3, 4 or 6 hours, 3 by default). After that it tries again on the next update day.

You can also start a run yourself with **More > Update now**. It still needs the green light and checks the feed, the
size, the free memory and the download, but it does not wait for standby, recordings or timers, because you are sitting there.

### A backup first, if you want one

Switch on **Backup before updates** and the plugin saves openATV's own image backup to a hard disk or USB stick before
it installs anything. It only does so when there is something to install. **No backup, no update:** if there is no
drive with enough room, or the backup fails, nothing is installed and you are told. The finished file must open as a zip and
must not be empty, but that does not prove it can be restored. It keeps the last three (1 to 5,
your choice) and only ever deletes backups it made itself. Restoring one is done by hand with openATV's software manager.

The backups are in the `images` folder of the drive, for example `/media/hdd/images`. **Automatic** takes the hard disk
first, then a USB stick. You can also pick one drive; if it is missing or full, nothing is installed.

While it installs:

- opkg is never stopped halfway, however long it takes.
- openATV lists the run as a background job and asks before you switch the receiver off or reboot it.
- An update cut off by a power failure is noticed at the next start and reported on the TV.

Afterwards the receiver restarts straight back into standby, if **Restart in standby after updates** is on (the default). A receiver that was woken from deep standby is switched off again instead. openATV normally switches the TV and the AV
receiver on over HDMI-CEC after every restart; the plugin skips that for its own restarts and wakeups.

### A check afterwards

Five minutes after the next start that follows an update, the plugin compares the receiver with how it was before:

- Are the services that were running before still running, including the softcam?
- Are the drives still mounted (network shares are left out), and is there still a network?
- Is any package half installed, does any plugin no longer load, is there a new crash log?

If something is missing, the next person to switch the receiver on sees a message. Picture and decryption cannot be
checked in standby. If Enigma2 does not start at all, openATV 8.0's own Open Recovery Manager steps in.

Automatic updates are **off** until you switch them on, and **Test mode** runs the checks without installing
anything.

## Why not just a cron job?

A cron job that runs `opkg update && opkg upgrade` installs whatever is waiting, at the set time, no matter what the receiver is doing. ATV AutoUpdate

- waits for a green feed traffic light and for standby, and stays out of the way of recordings, streams and shutdown timers,
- follows the rules of openATV's own online update, for example about which packages to leave alone, and replaces BusyBox during the restart instead of under the running system,
- restarts the receiver afterwards without switching on the TV or the AV receiver,
- can make a backup first, checks the receiver afterwards and tells you when something went wrong.

## What gets updated

What openATV's online update would install, by the same rules. With openATV's default settings that includes new drivers, softcams, picons, boot logos and spinners for the packages you have installed from a feed, while settings packages (channel lists) stay as they are.

Security fixes arrive the same way, as far as openATV or a third-party feed publishes them; the plugin cannot promise that a particular fix is among them. A new openATV version still has to be flashed.

Is it wise to update often? Any update can break something. The traffic light lowers that risk but does not remove it, which is what the backup and the self-check are for. If you prefer fewer updates, choose one day a week instead of every day.

## By hand or automatically

Updating by hand is a good habit, because you check things first and pick a quiet moment. The plugin does the
same, every time, and follows the rules of openATV's **Software update** screen:

| | By hand | ATV AutoUpdate |
| --- | --- | --- |
| Traffic light | You look at it | Has to be green |
| BusyBox and the files your software manager settings protect | Held back | Held back, read from the same settings |
| BusyBox update | Installed at the next restart | Installed at the next restart |
| Very large update | Warns and suggests flashing | Installs nothing above the same limit |
| Changed configuration files | Asks, or follows your setting | Follows your setting; if that is "ask", keeps your file |
| When | When you have time | At night, in standby, with nothing else going on |
| Record of what changed | On screen while it runs | Kept in a log, with old and new versions |

**What it cannot do:** it cannot read announcements in the forum, and a green light is not a promise that an
update is free of bugs. If you want to judge each update yourself, keep updating by hand.

## Screenshots

The settings page is openATV's own setup screen, so it follows your skin.

| Settings | One line per night |
| --- | --- |
| ![The settings page of ATV AutoUpdate](docs/screenshots/settings.png) | ![The overview log: nights with updates, quiet nights and one night that waited](docs/screenshots/log.png) |
| **Every package, with old and new version** | **What the next person sees after a problem** |
| ![The full log of one update run](docs/screenshots/log-details.png) | ![A warning on the TV listing what the self-check found](docs/screenshots/notice.png) |

The log is behind the blue button, **More > Show log**. The yellow button switches between the overview and the full log.

## Settings

The yellow button, **Check now**, shows the traffic light and the waiting updates without installing anything.

- **Days and time:** every day, Monday to Friday, the weekend, or the days you tick. The default is every day at 03:00.
- **Time window:** how long after the start time an update may still begin, 3 hours by default (1, 2, 3, 4 or 6).
- **Backup before updates:** off by default.
- **Backup drive:** automatic by default.
- **Backups to keep:** 3 by default, 1 to 5.
- **Restart in standby after updates:** on by default.
- **Wake from deep standby for updates:** off by default; for receivers that are switched off completely at night.
- **Show problems on the TV:** on by default; a failed or interrupted update, a finding of the self-check, or four weeks without a successful update.
- **Test mode:** off by default; checks everything but installs nothing.

The plugin speaks English, German and French and follows the receiver's language.
**Is your language missing?** [This short guide](CONTRIBUTING.md#translate-the-plugin) shows how to add it, no programming needed.

## What it does not do

- It never flashes an image. To upgrade to a new openATV version, for example from 7.6 to 8.0, you still have to flash it yourself.
- It cannot roll an update back by itself. With a backup, you restore it by hand.
- It does not choose packages. It installs what your configured feeds offer, by openATV's own rules, third-party feeds included.
- It never updates itself. Use **More > Update the plugin** to get a new release, or install it the way you installed the first one.

## Privacy and trust

- It contacts openATV's traffic light server (the same request the Software update screen makes, with your
  receiver model) and the feeds you already have. No telemetry, no accounts, no open ports, no extra feeds.
  The one exception is GitHub, and only when you press **More > Update the plugin**. The download is checked
  against the release's checksum. That catches a broken download, but not a hijacked account: the receiver
  has no gpg to check the signature, so [verify it by hand](#verify-the-download) if that matters to you.
- It is a small amount of plain Python that you can read, with automated tests. No compiled code.
- Releases are signed, see [Verify the download](#verify-the-download).

## Install

There is one package for all receiver models. It is tested with openATV 8.0.1 on a Vu+ Uno 4K SE; reports from other receivers are welcome.

**One command**, over SSH or telnet on the receiver:

```sh
wget -qO- https://raw.githubusercontent.com/DigitGram/atv-autoupdate/main/install.sh | sh
```

[The script](install.sh) installs the latest release and restarts the GUI so Enigma2 loads the plugin. The restart does not wait for a running recording, so run it when none is.

**Or with a USB stick, no terminal needed:**

1. Download the `.ipk` file from the [latest release](https://github.com/DigitGram/atv-autoupdate/releases/latest), copy it onto a USB stick and plug that into the receiver.
2. Open **File Commander** in the **Plugin Browser**, go to the USB stick, select the `.ipk` file, press **OK** and choose to install the package.
3. The plugin starts right away and asks whether to open its settings. No restart is needed. After an update of the plugin it asks to restart the GUI instead.

`atv-autoupdate.ipk` and `enigma2-plugin-extensions-atv-autoupdate_<version>_all.ipk` in a release are the same file. The first name never changes, so the script above always gets the newest release.

**Set it up:** open **ATV AutoUpdate** in the **Plugin Browser**, switch on **Automatic updates** and save with the green button. The defaults suit most receivers. If yours is usually switched off completely (deep standby), also switch on **Wake from deep standby for updates**.

**Update it** with **More > Update the plugin**, or run the install command again.

**Build it yourself** instead: `./build.sh` writes the package to `dist/` (needs `msgfmt` from gettext).

**Remove it** in the Plugin Browser or with `opkg remove enigma2-plugin-extensions-atv-autoupdate`. This also deletes its settings, log and status file; the backups stay. An update of the plugin keeps everything.

### Verify the download

Every release has a file `SHA256SUMS` with the checksums of the `.ipk` files, and `SHA256SUMS.asc`, its GPG signature. The signing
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

## Files on the receiver

| File | Purpose |
| --- | --- |
| `/etc/enigma2/atv-autoupdate.log` | Log of every run, trimmed to the last 1000 lines |
| `/etc/enigma2/atv-autoupdate.state` | Last run and result, a pending problem message, the list of its own backups, the snapshot for the self-check |
| `/etc/enigma2/atv-autoupdate.reboot` | Exists only during the restart after an update |
| `/etc/enigma2/atv-autoupdate.installing` | Exists only while opkg installs; left behind means the update was interrupted |

## Development

`schedule.py`, `history.py`, `runner.py`, `backup.py` and `selfcheck.py` are tested directly. `plugin.py` is tested against small stand-ins for the Enigma2 modules it uses. The real test is on a receiver.

```sh
python3 -m pyflakes src tests tools
python3 -m unittest discover -s tests
shellcheck build.sh po/update-pot.sh
./build.sh
```

After changing texts in `plugin.py` or `setup.xml`, run `po/update-pot.sh` and translate the new entries. The plugin icons are drawn by `tools/make_icon.py`. CI runs the tests on every push and attaches the `.ipk` to each published release. How to contribute is in [CONTRIBUTING.md](CONTRIBUTING.md).

## How it was made

ATV AutoUpdate is developed and maintained by DigitGram. The project is shaped by its requirements, design decisions and ongoing development.

AI-assisted tools were used during implementation and to support code quality improvements, testing, hardening and translations. All changes are reviewed and tested by the author, who is responsible for the final result.

The code is open, the test suite is available in `tests/`, and issues and pull requests are welcome.

## Support

ATV AutoUpdate is free and stays free. If it is useful to you, you can support its development on [GitHub Sponsors](https://github.com/sponsors/DigitGram) or [Liberapay](https://liberapay.com/DigitGram). Donations are voluntary and unlock nothing.

## License

Copyright (C) 2026 DigitGram. ATV AutoUpdate is free software: you can redistribute it and/or
modify it under the terms of the [GNU General Public License](LICENSE) as published by the
Free Software Foundation, either version 2 of the License, or (at your option) any later
version. It comes without any warranty. The icons are part of the project and under the same license.

ATV AutoUpdate is an independent project, not made or endorsed by the openATV team.
