"""Tests backup.py: which drive, which file counts as the new backup, and what may be deleted."""
import shutil
import sys
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "ATVAutoUpdate"))
import backup  # noqa: E402  Pure Python, imported without the plugin package and its Enigma2 modules.


class BackupFilesTest(unittest.TestCase):
	def setUp(self):
		self.drive = Path(tempfile.mkdtemp())
		self.addCleanup(shutil.rmtree, self.drive, ignore_errors=True)  # The zips are real and big, and /tmp is memory.
		(self.drive / "images").mkdir()

	def zip(self, name, size=backup.MIN_BYTES):
		"""A real zip of about `size` bytes, stored without compression."""
		path = self.drive / "images" / name
		with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as archive:
			archive.writestr("rootfs.tar.bz2", bytes(size))
		return str(path)

	def broken(self, name, how):
		"""A file of the right size and name that is no usable backup."""
		path = Path(self.zip(name))
		data = path.read_bytes()
		path.write_bytes(bytes(len(data)) if how == "zeros" else data[:-1000])
		return str(path)

	def test_only_a_new_full_zip_counts(self):
		self.zip("openatv-8.0-box-backup-1_usb.zip")
		before = backup.zips(str(self.drive))
		self.assertEqual(backup.newBackup(str(self.drive), before), "")
		self.zip("openatv-8.0-box-backup-2_usb.zip", size=100)
		self.assertEqual(backup.newBackup(str(self.drive), before), "")
		new = self.zip("openatv-8.0-box-backup-3_usb.zip")
		self.assertEqual(backup.newBackup(str(self.drive), before), new)

	def test_a_broken_archive_is_no_backup(self):
		before = backup.zips(str(self.drive))
		for number, how in enumerate(("zeros", "cut off")):
			self.broken(f"openatv-8.0-box-backup-{number}_usb.zip", how)
		self.assertEqual(backup.newBackup(str(self.drive), before), "", "the broken ones must not count")
		good = self.zip("openatv-8.0-box-backup-9_usb.zip")
		self.assertEqual(backup.newBackup(str(self.drive), before), good)

	def test_a_zip_without_entries_is_no_backup(self):
		path = self.drive / "images" / "empty.zip"
		with zipfile.ZipFile(path, "w"):
			pass
		self.assertFalse(backup.readable(str(path)))
		self.assertFalse(backup.readable(str(self.drive / "images" / "gone.zip")))

	def test_whatever_zipfile_raises_on_a_damaged_archive_is_no_backup(self):
		path = self.drive / "images" / "damaged.zip"
		with zipfile.ZipFile(path, "w") as archive:
			archive.writestr("rootfs.tar.bz2", b"x")
		data = bytearray(path.read_bytes())
		data[data.rindex(b"PK\x01\x02") + 6] = 99  # "Needs a zip version that does not exist": zipfile raises NotImplementedError.
		path.write_bytes(data)
		self.assertFalse(backup.readable(str(path)))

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
