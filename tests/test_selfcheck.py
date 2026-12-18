"""Tests selfcheck.py against a made-up /proc, mount table, routes and opkg status."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "ATVAutoUpdate"))
import selfcheck  # noqa: E402  Pure Python.

ROUTE = "Iface\tDestination\tGateway\nwlan0\t00000000\t0101A8C0\n"


class SelfCheckFilesTest(unittest.TestCase):
	def setUp(self):
		self.dir = Path(tempfile.mkdtemp())
		(self.dir / "proc").mkdir()
		(self.dir / "logs").mkdir()
		for name, file in (("PROC", "proc"), ("MOUNTS", "mounts"), ("ROUTES", "route"), ("STATUS", "status")):
			mock.patch.object(selfcheck, name, str(self.dir / file)).start()
		self.addCleanup(mock.patch.stopall)
		self.box(processes=(("oscam", 1), ("smbd", 1), ("sh", 1), ("enigma2", 40)),
			mounted=("/media/hdd ext4", "/media/autofs autofs", "/media tmpfs"), route=ROUTE, broken=("old-package",))

	def box(self, processes, mounted, route, broken):
		for path in (self.dir / "proc").iterdir():
			(path / "status").unlink()
			path.rmdir()
		for pid, (name, parent) in enumerate(processes, 100):
			(self.dir / "proc" / str(pid)).mkdir()
			(self.dir / "proc" / str(pid) / "status").write_text(f"Name:\t{name}\nPPid:\t{parent}\n")
		(self.dir / "mounts").write_text("".join(f"dev {line} rw 0 0\n" for line in mounted))
		(self.dir / "route").write_text(route)
		(self.dir / "status").write_text("".join(f"Package: {name}\nStatus: install ok half-installed\n\n" for name in broken))

	def crash(self, name, mtime):
		(self.dir / "logs" / name).write_text("x")
		os.utime(self.dir / "logs" / name, (mtime, mtime))

	def test_shares_that_mount_on_demand_are_not_missing(self):
		self.box(processes=(("oscam", 1),), mounted=("/media/hdd ext4", "/media/autofs/NAS cifs", "/media/net/Movies nfs"), route=ROUTE, broken=())
		before = selfcheck.snapshot([], 1000)
		self.assertEqual(before["mounts"], ["/media/hdd"])  # Not mounted five minutes after the restart means nothing for them.

	def test_only_what_is_new_counts(self):
		before = selfcheck.snapshot(["Extensions/Broken"], 1000)
		self.assertEqual(before["services"], ["oscam", "smbd"])
		self.assertEqual(before["mounts"], ["/media/hdd"])
		self.crash("enigma2_crash_old.log", 500)
		self.assertEqual(selfcheck.compare(before, ["Extensions/Broken"], str(self.dir / "logs")), [])

	def test_finds_what_went_missing(self):
		before = selfcheck.snapshot([], 1000)
		self.box(processes=(("smbd", 40),), mounted=(), route="Iface\tDestination\n", broken=("old-package", "enigma2"))
		self.crash("enigma2_crash_new.log", 2000)
		self.assertEqual(selfcheck.compare(before, ["Extensions/Foo"], str(self.dir / "logs")), [
			["service", "oscam"], ["mount", "/media/hdd"], ["network", ""], ["package", "enigma2"],
			["plugin", "Extensions/Foo"], ["crash", "enigma2_crash_new.log"]])


if __name__ == "__main__":
	unittest.main()
