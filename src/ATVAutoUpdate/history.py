"""Reads the log back into runs and results. Pure Python, no Enigma2 imports."""
import re
from datetime import datetime

RUN_GAP = 900  # Lines further apart than this many seconds belong to different runs.
WAITING = ("light", "list_failed")  # The plugin tries again later the same night.

# How runner.py and plugin.py log each result, with the code that plugin.py's describe() translates.
# The last match of a run counts, so "available" is replaced by "updated" once the upgrade is done.
RESULTS = [(re.compile(pattern), code) for pattern, code in (
	(r"Traffic light for \S+: (yellow|red|unknown)", "light"),
	(r"opkg list-upgradable failed", "list_failed"),
	(r"No updates available\.", "uptodate"),
	(r"(\d+) update\(s\) available:", "available"),
	(r"(\d+) updates are more than openATV's limit of (\d+)", "too_many"),
	(r"Only (\d+) MB free", "low_flash"),
	(r"opkg upgrade failed \(exit (-?\d+)\)", "upgrade_failed"),
	(r"Upgrade finished, (\d+) package", "updated"),
	(r"Unexpected error: (.*)", "unexpected"),
	(r"The last update was interrupted", "interrupted"),
	(r"No successful update for (\d+) days", "stale"),
	(r"No update in the time window \((.*)\)\.", "skipped"),
)]
IMAGE = re.compile(r"openatv-version-info \S+ -> (\S+)-(\d{4})(\d\d)(\d\d)")
DURATION = re.compile(r"The update took (\d+) min (\d+) s")


def runs(lines):
	"""Groups log lines into runs, oldest first: {"start", "title", "lines": [(time, text)]}."""
	found = []
	last = None
	for line in lines:
		try:
			stamp = datetime.strptime(line[:19], "%Y-%m-%d %H:%M:%S")
		except ValueError:
			continue
		text = line[20:]
		marker = text.startswith("---")
		if marker or last is None or (stamp - last).total_seconds() > RUN_GAP:
			found.append({"start": stamp, "title": text.strip("- ") if marker else "", "lines": []})
		last = stamp
		if not marker:
			found[-1]["lines"].append((stamp, text))
	return found


def summarize(run):
	"""The result of one run, or None when nothing happened in it."""
	entry = {"start": run["start"], "test": "test mode" in run["title"], "code": "", "args": [], "image": None, "seconds": None, "restarted": None}
	for stamp, text in run["lines"]:
		for pattern, code in RESULTS:
			match = pattern.match(text)
			if match:
				entry["code"] = code
				entry["args"] = [int(value) if value.isdigit() else value for value in match.groups()]
		match = IMAGE.match(text)
		if match:
			entry["image"] = (match[1], f"{match[4]}.{match[3]}.{match[2]}")
		match = DURATION.match(text)
		if match:
			entry["seconds"] = int(match[1]) * 60 + int(match[2])
		if text.startswith("Started after the update reboot"):
			entry["restarted"] = stamp
	return entry if entry["code"] else None


def overview(lines):
	"""One entry per night, newest first. Nights without updates in a row become one entry with "since"."""
	entries = [entry for entry in map(summarize, runs(lines)) if entry]
	entries = [entry for entry in entries if not entry["test"] or entry is entries[-1]]
	result = []
	for entry in entries:
		previous = result[-1] if result else None
		if previous and previous["code"] in WAITING and previous["start"].date() == entry["start"].date():
			result.pop()  # A later try the same night says more than the wait before it.
			previous = result[-1] if result else None
		if previous and previous["code"] == entry["code"] == "uptodate":
			entry["since"] = previous.get("since", previous["start"])
			result.pop()
		result.append(entry)
	return result[::-1]
