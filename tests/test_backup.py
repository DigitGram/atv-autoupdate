"""Tests backup.py: which drive, which file counts as the new backup, and what may be deleted."""
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "ATVAutoUpdate"))
import backup  # noqa: E402  Pure Python, imported without the plugin package and its Enigma2 modules.


class BackupFilesTest(unittest.TestCase):
	def setUp(self):
		self.drive = Path(tempfile.mkdtemp())
		(self.drive / "images").mkdir()

	def zip(self, name, size=backup.MIN_BYTES):
		path = self.drive / "images" / name
		with open(path, "wb") as fd:
			fd.truncate(size)
		return str(path)

	def test_only_a_new_full_zip_counts(self):
		self.zip("openatv-8.0-box-backup-1_usb.zip")
		before = backup.zips(str(self.drive))
		self.assertEqual(backup.newBackup(str(self.drive), before), "")
		self.zip("openatv-8.0-box-backup-2_usb.zip", size=100)
		self.assertEqual(backup.newBackup(str(self.drive), before), "")
		new = self.zip("openatv-8.0-box-backup-3_usb.zip")
		self.assertEqual(backup.newBackup(str(self.drive), before), new)

	def test_prune_deletes_only_our_older_backups(self):
		theirs = self.zip("openatv-8.0-box-backup-0_usb.zip")
		ours = [self.zip(f"openatv-8.0-box-backup-{number}_usb.zip") for number in (1, 2, 3)]
		unplugged = "/media/nowhere/images/openatv-backup.zip"
		kept = backup.prune([unplugged, str(self.drive / "images" / "gone.zip"), *ours], 2)
		self.assertEqual(kept, [unplugged, *ours[1:]])
		self.assertFalse(Path(ours[0]).exists())
		self.assertTrue(Path(theirs).exists() and Path(ours[1]).exists() and Path(ours[2]).exists())

	def test_drive_must_be_mounted_with_room(self):
		media = Path(tempfile.mkdtemp())
		for name in ("hdd", "net", "usb"):
			(media / name).mkdir()
		usage = lambda path: types.SimpleNamespace(used=500, free=2000)
		with mock.patch.object(backup, "MEDIA", str(media)), mock.patch.object(backup, "disk_usage", usage):
			with mock.patch.object(backup, "ismount", lambda path: not path.endswith("hdd")):
				self.assertEqual(backup.findDrive(), str(media / "usb"))  # hdd is only a folder, net is skipped.
			with mock.patch.object(backup, "ismount", lambda path: True):
				self.assertEqual(backup.findDrive(), str(media / "hdd"))
				with mock.patch.object(backup, "disk_usage", lambda path: types.SimpleNamespace(used=500, free=900)):
					self.assertEqual(backup.findDrive(), "")
				self.assertEqual(backup.findDrive(str(media / "usb")), str(media / "usb"))  # Chosen over the hard disk.
				self.assertEqual(backup.findDrive(str(media / "gone")), "")  # Never another one instead.
				self.assertEqual(backup.drives(), [str(media / "hdd"), str(media / "usb")])


class Screen76:
	"""openATV 7.6 passes four values."""

	def runImageBackup(self, answer):
		label, slot, target, recovery = answer
		self.session.openWithCallback(None, "Console", cmdlist=["/tmp/imagebackup.sh"])
		self.asked = (slot, target)


class Screen80(Screen76):
	def runImageBackup(self, answer):
		label, slot, target, recovery, distro, version = answer
		self.session.openWithCallback(None, "Console", cmdlist=["/tmp/imagebackup.sh"])
		self.asked = (slot, target)


class BrokenScreen:
	def runImageBackup(self, answer):
		raise AttributeError("openATV changed")


class WriteScriptTest(unittest.TestCase):
	def run_with(self, screenClass, slot=None):
		session = types.SimpleNamespace()

		def instantiate(cls):
			screen = cls()
			screen.session = session
			return screen
		session.instantiateDialog = instantiate
		multiboot = types.SimpleNamespace(canMultiBoot=lambda: slot is not None, getCurrentSlotCode=lambda: slot)
		modules = {
			"Screens": types.ModuleType("Screens"),
			"Screens.ImageBackup": types.SimpleNamespace(ImageBackup=screenClass),
			"Tools": types.ModuleType("Tools"),
			"Tools.MultiBoot": types.SimpleNamespace(MultiBoot=multiboot),
		}
		with mock.patch.dict(sys.modules, modules):
			screen, commands = backup.writeScript(session, "/media/hdd")
		self.assertIs(screen.session, session)  # The screen gets the real session back.
		return screen, commands

	def test_takes_the_commands_from_openatv(self):
		for screenClass in (Screen76, Screen80):
			screen, commands = self.run_with(screenClass)
			self.assertEqual(commands, ["/tmp/imagebackup.sh"])
			self.assertEqual(screen.asked, ("slotCode", "/media/hdd"))
		self.assertEqual(self.run_with(Screen80, slot="2")[0].asked[0], "2")

	def test_a_changed_openatv_gives_no_commands(self):
		self.assertEqual(self.run_with(BrokenScreen)[1], [])


if __name__ == "__main__":
	unittest.main()
