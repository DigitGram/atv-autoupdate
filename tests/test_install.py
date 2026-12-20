"""install.sh, run with stand-ins for the receiver's commands."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "install.sh"


def run(failing=""):
	"""Run install.sh and return its exit code and the commands it called."""
	with tempfile.TemporaryDirectory() as folder:
		calls = Path(folder, "calls")
		calls.touch()
		for name in ("wget", "opkg", "rm", "init", "sleep"):
			fake = Path(folder, name)
			fake.write_text(f'#!/bin/sh\necho "{name} $1" >> "{calls}"\nexit {int(name == failing)}\n')
			fake.chmod(0o755)
		path = f"{folder}{os.pathsep}{os.environ['PATH']}"
		code = subprocess.run(["sh", str(SCRIPT)], env={**os.environ, "PATH": path}, capture_output=True).returncode
		return code, calls.read_text().splitlines()


class InstallTest(unittest.TestCase):
	def test_installs_and_restarts_the_gui(self):
		code, calls = run()
		self.assertEqual(code, 0)
		self.assertEqual(calls, ["wget -qO", "opkg install", "rm /tmp/atv-autoupdate.ipk", "init 4", "sleep 2", "init 3"])

	def test_a_failed_step_leaves_the_gui_alone(self):
		for failing in ("wget", "opkg"):
			code, calls = run(failing)
			self.assertNotEqual(code, 0)
			self.assertFalse([call for call in calls if call.startswith("init")], failing)


if __name__ == "__main__":
	unittest.main()
