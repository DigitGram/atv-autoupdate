"""Compares the receiver before and after an update: what ran, what was mounted, what broke.

Only reports what was there before and is gone now, or what broke since. Picture and decryption
cannot be checked while the box is in standby.
"""
from os import listdir
from os.path import getmtime, join

PROC = "/proc"
MOUNTS = "/proc/mounts"
ON_DEMAND = ("/media/autofs/", "/media/net/")  # Network shares that openATV mounts when something opens them.
ROUTES = "/proc/net/route"
STATUS = "/var/lib/opkg/status"
TRANSIENT = ("sh", "sleep", "python3", "opkg", "recovery-manage")  # Come and go, not services.
BROKEN = ("half-installed", "half-configured", "unpacked")


def processes():
	"""(name, parent) of every running process."""
	for pid in listdir(PROC):
		if pid.isdigit():
			try:
				with open(join(PROC, pid, "status")) as fd:
					fields = dict(line.rstrip("\n").split(":\t", 1) for line in fd if ":\t" in line)
				yield fields["Name"], fields.get("PPid")
			except (OSError, KeyError):
				pass  # Ended while we looked.


def lines(path):
	try:
		with open(path, errors="replace") as fd:
			return fd.read().splitlines()
	except OSError:
		return []


def mounts():
	found = (line.split() for line in lines(MOUNTS))
	return sorted({part[1] for part in found if len(part) > 2 and part[1].startswith("/media/") and not part[1].startswith(ON_DEMAND) and part[2] not in ("autofs", "tmpfs")})


def hasNetwork():
	return any(line.split()[1:2] == ["00000000"] for line in lines(ROUTES))  # A default route.


def brokenPackages():
	name, broken = "", []
	for line in lines(STATUS):
		if line.startswith("Package: "):
			name = line[9:]
		elif line.startswith("Status: ") and line.split()[-1] in BROKEN:
			broken.append(name)
	return sorted(broken)


def snapshot(pluginErrors, now):
	"""What works right now. `pluginErrors` are the plugins openATV could not load."""
	return {
		"time": now,
		"services": sorted({name for name, parent in processes() if parent == "1" and name not in TRANSIENT}),
		"mounts": mounts(),
		"network": hasNetwork(),
		"packages": brokenPackages(),
		"plugins": sorted(pluginErrors),
	}


def compare(before, pluginErrors, crashFolder):
	"""The problems that are new since `before`, as [kind, name]."""
	running = {name for name, parent in processes()}
	mounted = mounts()
	problems = [["service", name] for name in before["services"] if name not in running]
	problems += [["mount", path] for path in before["mounts"] if path not in mounted]
	if before["network"] and not hasNetwork():
		problems.append(["network", ""])
	problems += [["package", name] for name in brokenPackages() if name not in before["packages"]]
	problems += [["plugin", name] for name in sorted(pluginErrors) if name not in before["plugins"]]
	try:
		crashes = sorted(name for name in listdir(crashFolder) if "crash" in name and getmtime(join(crashFolder, name)) > before["time"])
	except OSError:
		crashes = []
	return problems + [["crash", name] for name in crashes]
