#!/usr/bin/env python3
"""Does the blocking work outside of Enigma2: feed traffic light and opkg.

The plugin starts this as a separate process so the GUI never freezes.
The last line of stdout is "RESULT <json>", which the plugin reads.

Usage:
  runner.py run --box BOXNAME [--dry-run | --check] [--hold CATEGORIES] [--distro NAME] [--limit N] [--conffiles Y|N]
  runner.py plugin --current VERSION [--install]
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

AMPEL_URL = os.environ.get("ATVAU_AMPEL_URL", "https://ampel.mynonpublic.com/status/index.php?boxname={box}")
OPKG = os.environ.get("ATVAU_OPKG", "/usr/bin/opkg")
LOG_FILE = os.environ.get("ATVAU_LOG", "/etc/enigma2/atv-autoupdate.log")
INSTALLING_FLAG = os.environ.get("ATVAU_INSTALLING", "/etc/enigma2/atv-autoupdate.installing")
BUSYBOX_FLAG = os.environ.get("ATVAU_BUSYBOX_FLAG", "/etc/enigma2/.busybox_update_required")
MIN_FREE_MB = int(os.environ.get("ATVAU_MIN_FREE_MB", "30"))
RELEASES_URL = os.environ.get("ATVAU_RELEASES_URL", "https://github.com/DigitGram/atv-autoupdate/releases")
PACKAGE = "enigma2-plugin-extensions-atv-autoupdate_{version}_all.ipk"
MAX_DOWNLOAD_BYTES = 5 * 1024 * 1024
LOG_KEEP_LINES = 1000


def say(text):
	try:
		print(text, flush=True)
	except OSError:  # The plugin that started us is gone (BrokenPipeError).
		pass


def log(text):
	stamp = time.strftime("%Y-%m-%d %H:%M:%S")
	lines = [f"{stamp} {line}" for line in str(text).rstrip().splitlines() or [""]]
	try:  # The file first: a run that outlives the GUI has nobody left to read the output.
		with open(LOG_FILE, "a") as fd:
			fd.write("\n".join(lines) + "\n")
	except OSError:
		pass
	say("\n".join(lines))


def trim_log():
	try:
		with open(LOG_FILE, errors="replace") as fd:
			lines = fd.readlines()
		if len(lines) > LOG_KEEP_LINES:
			with open(LOG_FILE + ".tmp", "w") as fd:
				fd.writelines(lines[-LOG_KEEP_LINES:])
			os.replace(LOG_FILE + ".tmp", LOG_FILE)  # A power cut never leaves a half log.
	except OSError:
		pass


def result(status, code, message, args=(), packages=None, **more):
	"""`message` is English for the log, the plugin translates `code` with `args`."""
	say("RESULT " + json.dumps({"status": status, "code": code, "args": list(args), "message": message, "packages": packages or [], **more}))
	return 0


def feed_status(box):
	"""Read the openATV feed traffic light the same way the Online Update screen does.
	Returns "green", "yellow", "red" or "unknown"."""
	try:
		with urlopen(AMPEL_URL.format(box=box), timeout=20) as fd:
			page = fd.read()
	except Exception as err:  # Any network problem means: we do not know.
		log(f"Traffic light unreachable: {err}")
		return "unknown"
	if b"rot.png" in page:
		return "red"
	if b"gelb.png" in page:
		return "yellow"
	if b"gruen.png" in page:
		return "green"
	return "unknown"


# The same filters as openATV's own online update (isExcluded in Components/Opkg.py).
# BusyBox is always held back; the other categories only when the matching "overwrite"
# option of openATV's software manager is off. The plugin passes those as --hold.
HOLD_MARKERS = {
	"settings": "-settings-",
	"drivers": "kernel-module-",
	"emus": "-softcams-",
	"picons": "-picons-",
	"bootlogo": "-bootlogo",
}


def held_back(name, hold, distro):
	if "busybox" in name:
		return True
	if any(category in hold and marker in name for category, marker in HOLD_MARKERS.items()):
		return True
	return "spinner" in hold and f"{distro}-spinner" in name


def opkg(*args, answer=None, timeout=600):
	# Some opkg builds ask whether to replace a modified config file. `answer` is openATV's
	# "overwrite config files" setting, given once for every possible question.
	try:
		proc = subprocess.run([OPKG, *args], input=f"{answer}\n" * 100 if answer else "", capture_output=True, text=True, errors="replace", timeout=timeout)
	except subprocess.TimeoutExpired:  # Stopped by us, reported like any other opkg failure.
		return 124, f"opkg {args[0]} took longer than {timeout} s and was stopped."
	return proc.returncode, (proc.stdout + proc.stderr).strip()


def upgradable():
	rc, out = opkg("list-upgradable")
	packages = []
	for line in out.splitlines():
		parts = [part.strip() for part in line.split(" - ")]
		if len(parts) == 3 and parts[0] and " " not in parts[0]:
			packages.append(tuple(parts))
	return rc, out, packages


def remove_file(path):
	try:
		os.remove(path)
	except OSError:
		pass


def cmd_run(args):
	trim_log()
	mode = " (test mode)" if args.dry_run else ""  # --check is the look before a backup, not a test.
	log(f"--- Update run{mode} ---")

	light = feed_status(args.box)
	log(f"Traffic light for {args.box}: {light}")
	if light != "green":
		return result("blocked", "light", f"Feed traffic light is {light}", [light])

	rc, out = opkg("update")
	if rc != 0:
		log(f"opkg update reported problems (exit {rc}):\n{out}")
		# Like openATV: single feeds may fail, but never upgrade with stale lists of the main feed.
		if not any("Updated source" in line and f"{args.distro}-all" in line for line in out.splitlines()):
			log("The main feed could not be loaded.")
			return result("retry", "list_failed", "Could not read the package list")

	rc, out, packages = upgradable()
	if rc != 0:
		log(f"opkg list-upgradable failed (exit {rc}):\n{out}")
		return result("retry", "list_failed", "Could not read the package list")

	hold = set(filter(None, args.hold.split(",")))
	held = [package for package in packages if held_back(package[0], hold, args.distro)]
	# enigma2.sh reinstalls only "busybox" itself. Its subpackages stay held, as in openATV, and must not
	# count as an update, or the box would report "updated" and restart every night.
	busybox = [package[0] for package in held if package[0] == "busybox"]
	install = [package for package in packages if package not in held]
	if held:
		log("Held back, as in openATV's own update: " + ", ".join(package[0] for package in held))
	shown = [f"{name} {old} -> {new}" for name, old, new in install + [package for package in held if package[0] in busybox]]
	if not shown:
		log("No updates available.")
		return result("uptodate", "uptodate", "No updates available")
	log(f"{len(shown)} update(s) available:\n" + "\n".join(shown))

	if len(install) > args.limit:
		log(f"{len(install)} updates are more than openATV's limit of {args.limit}. openATV recommends an online flash in that case, so nothing is installed.")
		return result("error", "too_many", f"{len(install)} updates, more than the limit of {args.limit}", [len(install), args.limit], shown)

	free_mb = shutil.disk_usage("/").free // (1024 * 1024)  # Before the backup: it would be for nothing.
	if free_mb < MIN_FREE_MB:
		log(f"Only {free_mb} MB free in flash, need {MIN_FREE_MB} MB.")
		return result("error", "low_flash", f"Not enough free flash memory ({free_mb} MB)", [free_mb], shown)

	if args.dry_run or args.check:
		return result("available", "available", f"{len(shown)} update(s) available", [len(shown)], shown)

	names = [package[0] for package in held]
	rc = 0
	hold_failed = 0
	downloaded = True
	try:
		if names:
			rc, out = opkg("flag", "hold", *names)
			if rc != 0:
				log(f"opkg flag hold failed (exit {rc}):\n{out}")
				hold_failed = rc
		if rc == 0 and install:
			# Fetch everything first. This may take long on slow lines, and stopping it changes nothing.
			rc, out = opkg("upgrade", "--download-only", timeout=3600)
			if rc != 0:
				downloaded = False
				log(f"Downloading the updates failed (exit {rc}):\n{out}")
			else:
				with open(INSTALLING_FLAG, "w") as fd:  # Left behind only if the box dies during the upgrade.
					fd.write(str(os.getpid()))  # Tells the plugin whether this run is still going.
				log(f"Installing {len(install)} package(s).")
				# No time limit: killing opkg while it installs leaves the box half upgraded.
				rc, out = opkg("upgrade", answer=args.conffiles, timeout=None)
				log(out)
	finally:
		if names:
			opkg("flag", "ok", *names)
		remove_file(INSTALLING_FLAG)
	if hold_failed:
		return result("error", "hold_failed", f"opkg could not hold back packages (exit {hold_failed})", [hold_failed], shown)
	if not downloaded:
		return result("retry", "download_failed", "Downloading the updates failed")
	if rc != 0:
		log(f"opkg upgrade failed (exit {rc}).")
		# Did anything get installed? Only then is a restart worth it: a package that fails for good would
		# otherwise restart the receiver every night. When in doubt, say yes.
		list_rc, _, left = upgradable()
		pending = {package[0] for package in left}
		changed = rc < 0 or list_rc != 0 or any(package[0] not in pending for package in install)
		return result("error", "upgrade_failed", f"opkg upgrade failed (exit {rc})", [rc], shown, changed=changed)
	if busybox:
		# Picked up by enigma2.sh after Enigma2 quits for a restart or deep standby, as openATV does it.
		with open(BUSYBOX_FLAG, "w") as fd:
			fd.write(" ".join([OPKG, "install", "--force-reinstall", *busybox]) + "\n")
		log("BusyBox is installed during the next restart, as openATV does it.")
	log(f"Upgrade finished, {len(shown)} package(s) updated.")
	return result("updated", "updated", f"{len(shown)} package(s) updated", [len(shown)], shown)


def version_tuple(text):
	return tuple(int(part) for part in text.split("."))


def download(url):
	with urlopen(url, timeout=30) as fd:
		data = fd.read(MAX_DOWNLOAD_BYTES + 1)
	if len(data) > MAX_DOWNLOAD_BYTES:
		raise ValueError(f"{url} is larger than {MAX_DOWNLOAD_BYTES} bytes")
	return data


def cmd_plugin(args):
	"""Looks up the newest release and installs it with --install. GitHub redirects /latest to the tag page.
	The checksum catches a broken download, not a hijacked account: the receiver has no gpg to check the signature."""
	try:
		with urlopen(f"{RELEASES_URL}/latest", timeout=20) as fd:
			version = fd.geturl().rsplit("/", 1)[-1].lstrip("v")
		if not re.fullmatch(r"\d+\.\d+\.\d+", version):  # It goes into a URL and a file name below.
			raise ValueError(f"unexpected release {version!r}")
	except Exception as err:
		return result("error", "plugin_check_failed", f"Could not look up the newest version: {err}")
	if version_tuple(version) <= version_tuple(args.current):
		return result("uptodate", "plugin_latest", f"{args.current} is the newest version", [args.current])
	if not args.install:
		return result("available", "plugin_available", f"Version {version} is available", [version])

	name = PACKAGE.format(version=version)
	try:
		sums = download(f"{RELEASES_URL}/download/v{version}/SHA256SUMS").decode(errors="replace")
		package = download(f"{RELEASES_URL}/download/v{version}/{name}")
	except Exception as err:
		return result("error", "plugin_download_failed", f"Could not download version {version}: {err}")
	listed = [line.split() for line in sums.splitlines()]
	expected = next((parts[0] for parts in listed if len(parts) == 2 and parts[1].lstrip("*") == name), None)
	if expected != hashlib.sha256(package).hexdigest():
		return result("error", "plugin_bad_checksum", f"The download of version {version} does not match its checksum")
	with tempfile.TemporaryDirectory() as folder:
		path = os.path.join(folder, name)
		with open(path, "wb") as fd:
			fd.write(package)
		rc, out = opkg("install", path, timeout=300)
	if rc != 0:
		say(out)
		return result("error", "plugin_install_failed", f"opkg install failed (exit {rc})", [rc])
	return result("updated", "plugin_updated", f"Version {version} installed", [version])


def main(argv=None):
	parser = argparse.ArgumentParser()
	sub = parser.add_subparsers(dest="command", required=True)
	plugin = sub.add_parser("plugin", help="look up the newest plugin release, and install it with --install")
	plugin.add_argument("--current", required=True)
	plugin.add_argument("--install", action="store_true")
	run = sub.add_parser("run")
	run.add_argument("--box", required=True)
	run.add_argument("--dry-run", action="store_true")
	run.add_argument("--check", action="store_true", help="only list the updates, before a backup")
	run.add_argument("--hold", default="settings,drivers,emus,picons,bootlogo,spinner", help="categories to hold back, comma separated")
	run.add_argument("--distro", default="openatv")
	run.add_argument("--limit", type=int, default=200, help="openATV's UpdateLimit")
	run.add_argument("--conffiles", choices=("Y", "N"), default="N", help="answer when opkg asks about a modified config file")
	args = parser.parse_args(argv)
	try:
		return cmd_run(args) if args.command == "run" else cmd_plugin(args)
	except Exception as err:  # Never leave the plugin without a result line.
		log(f"Unexpected error: {err!r}")
		return result("error", "unexpected", f"Unexpected error: {err}", [str(err)])


if __name__ == "__main__":
	sys.exit(main())
