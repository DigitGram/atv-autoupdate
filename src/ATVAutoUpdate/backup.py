"""openATV's own image backup, run without showing its screen.

openATV builds the backup script inside Screens.ImageBackup, there is no function to call. So we create
that screen without opening it, let it write its script, take the script instead of the console window it
would open, and run it ourselves. No backup logic is copied, so it follows every box openATV supports.
"""
from glob import glob
from os import listdir, remove
from os.path import dirname, exists, getsize, isdir, ismount, join, realpath
from shutil import disk_usage
from zipfile import ZipFile

MEDIA = "/media"
SKIP = ("net", "autofs", "upnp")
MIN_BYTES = 10 * 1024 * 1024  # A smaller zip is not a backup.


def drives():
	"""The mounted disks and sticks, /media/hdd and /media/usb first."""
	try:
		names = sorted(listdir(MEDIA), key=lambda name: (name != "hdd", name != "usb", name))
	except OSError:
		return []
	return [join(MEDIA, name) for name in names if name not in SKIP and ismount(realpath(join(MEDIA, name)))]


def findDrive(chosen="auto"):
	"""The drive the backup goes to, or "": the chosen one, or with "auto" the first with room."""
	try:
		needed = 2 * disk_usage("/").used  # openATV packs a tar of the flash and zips it next to it.
	except OSError:
		return ""
	for path in drives():
		try:
			if chosen in ("auto", path) and disk_usage(path).free > needed:
				return path
		except OSError:
			pass
	return ""


def zips(drive):
	return set(glob(join(drive, "images", "*-backup-*.zip")))


def readable(path):
	"""A zip keeps its table of contents at the end, so opening it also catches a cut-off file. Reading
	every byte to check the CRCs would take minutes on a slow stick, so a restore stays untested."""
	try:
		with ZipFile(path) as archive:
			return bool(archive.namelist())
	except Exception:  # zipfile raises more than BadZipFile on damaged data.
		return False


def newBackup(drive, before):
	"""The zip openATV added since `before`, or "". openATV removes the zip itself when packing fails."""
	found = [path for path in zips(drive) - before if getsize(path) >= MIN_BYTES and readable(path)]
	return max(found) if found else ""


class Capture:
	"""Stands in for the session inside openATV's screen, to catch the console window it would open."""

	def __init__(self):
		self.commands = []

	def openWithCallback(self, callback, screen, *args, **kwargs):
		self.commands = kwargs.get("cmdlist") or []

	def open(self, *args, **kwargs):
		pass  # openATV's error message when it cannot create the folder: no commands, so no backup.


def writeScript(session, drive):
	"""Returns openATV's backup screen and the commands it wants to run for a backup to `drive`.
	The caller closes the screen with session.deleteDialog() only after the backup: openATV still fills it."""
	from Screens.ImageBackup import ImageBackup
	from Tools.MultiBoot import MultiBoot

	screen = session.instantiateDialog(ImageBackup)
	slot = MultiBoot.getCurrentSlotCode() if MultiBoot.canMultiBoot() else "slotCode"  # As openATV's own list.
	capture = Capture()
	realSession, screen.session = screen.session, capture
	try:
		try:
			screen.runImageBackup(("", slot, drive, False, None, None))  # openATV 8.0
		except ValueError:
			screen.runImageBackup(("", slot, drive, False))  # openATV 7.6
	except Exception as err:  # openATV changed its screen: report a failed backup, install nothing.
		print(f"[ATVAutoUpdate] openATV's backup screen failed: {err}")
		capture.commands = []
	finally:
		screen.session = realSession
	return screen, capture.commands


def prune(backups, keep):
	"""Deletes our own older backups and returns the list to remember. Only files on that list are touched."""
	present = [path for path in backups if exists(path)]
	unplugged = [path for path in backups if not isdir(dirname(path))]  # Remember them for later.
	left = []
	for path in present[:-keep]:
		try:
			remove(path)
		except OSError:
			left.append(path)
	return unplugged + left + present[-keep:]
