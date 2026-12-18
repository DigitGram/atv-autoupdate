"""Reads the log back into runs and results. Pure Python, no Enigma2 imports."""
import re
from datetime import datetime

RUN_GAP = 900  # Lines further apart than this many seconds belong to different runs.
WAITING = ("light", "list_failed", "download_failed", "available")  # Followed by more the same night.

# How runner.py and plugin.py log each result, with the code that plugin.py's describe() translates.
# The last match of a run counts, so "available" is replaced by "updated" once the upgrade is done.
RESULTS = [(re.compile(pattern), code) for pattern, code in (
	(r"Traffic light for \S+: (yellow|red|unknown)", "light"),
	(r"opkg list-upgradable failed", "list_failed"),
	(r"The main feed could not be loaded", "list_failed"),
	(r"Downloading the updates failed", "download_failed"),
	(r"No drive for the backup", "no_backup_drive"),
	(r"The backup failed", "backup_failed"),
	(r"No updates available\.", "uptodate"),
	(r"(\d+) update\(s\) available:", "available"),
	(r"(\d+) updates are more than openATV's limit of (\d+)", "too_many"),
	(r"Only (\d+) MB free", "low_flash"),
	(r"opkg flag hold failed \(exit (-?\d+)\)", "hold_failed"),
	(r"opkg upgrade failed \(exit (-?\d+)\)", "upgrade_failed"),
	(r"Upgrade finished, (\d+) package", "updated"),
	(r"Unexpected error: (.*)", "unexpected"),
	(r"The last update was interrupted", "interrupted"),
	(r"No successful update for (\d+) days", "stale"),
	(r"No update in the time window \((.*)\)\.", "skipped"),
)]
IMAGE = re.compile(r"openatv-version-info \S+ -> (\S+)-(\d{4})(\d\d)(\d\d)")
DURATION = re.compile(r"The update took (\d+) min (\d+) s")
PROBLEM = re.compile(r"Self-check problem \((\w+)\): (.*)")


def runs(lines):
	"""Groups log lines into runs, oldest first: {"start", "title", "lines": [(time, text)]}."""
	found = []
	last = None
	installing = False  # opkg writes nothing to the log until it is done, however long that takes.
	for line in lines:
		try:
			stamp = datetime.strptime(line[:19], "%Y-%m-%d %H:%M:%S")
		except ValueError:
			continue
		text = line[20:]
		marker = text.startswith("---")
		if marker or last is None or (not installing and (stamp - last).total_seconds() > RUN_GAP):
			installing = False
			found.append({"start": stamp, "title": text.strip("- ") if marker else "", "lines": []})
		last = stamp
		if not marker:
			found[-1]["lines"].append((stamp, text))
		if re.match(r"Installing \d+ package\(s\)|Creating a backup", text):
			installing = True
		elif text.startswith(("Upgrade finished", "opkg upgrade failed", "Unexpected error", "Backup finished", "The backup failed")):
			installing = False
	return found


def summarize(run):
	"""The result of one run, or None when nothing happened in it."""
	entry = {"start": run["start"], "test": "test mode" in run["title"], "code": "", "args": [], "image": None, "seconds": None, "restarted": None, "backup": False, "check": None}
	problems = []
	for stamp, text in run["lines"]:
		for pattern, code in RESULTS:
			match = pattern.match(text)
			if match:
				entry["code"] = code
				entry["args"] = [int(value) if value.lstrip("-").isdigit() else value for value in match.groups()]
		match = IMAGE.match(text)
		if match:
			entry["image"] = (match[1], f"{match[4]}.{match[3]}.{match[2]}")
		match = DURATION.match(text)
		if match:
			entry["seconds"] = int(match[1]) * 60 + int(match[2])
		match = PROBLEM.match(text)
		if match:
			problems.append([match[1], match[2]])
		if text.startswith("Self-check after the update:"):
			entry["check"] = problems
		if text.startswith("Backup finished"):
			entry["backup"] = True
		if text.startswith("Started after the update reboot"):
			entry["restarted"] = stamp
	return entry if entry["code"] or entry["check"] is not None else None


def overview(lines):
	"""One entry per night, newest first. Nights without updates in a row become one entry with "since"."""
	entries = []
	for entry in map(summarize, runs(lines)):
		if entry and entry["code"]:
			entries.append(entry)
		elif entry and entries:
			entries[-1]["check"] = entry["check"]  # Checked days later, after a restart by hand.
	entries = [entry for entry in entries if not entry["test"] or entry is entries[-1]]
	result = []
	for entry in entries:
		previous = result[-1] if result else None
		if previous and previous["code"] in WAITING and previous["start"].date() == entry["start"].date():
			result.pop()  # A later try the same night says more than the wait before it.
			entry["backup"] = entry["backup"] or previous["backup"]
			previous = result[-1] if result else None
		if previous and previous["code"] == entry["code"] == "uptodate":
			entry["since"] = previous.get("since", previous["start"])
			result.pop()
		result.append(entry)
	return result[::-1]
