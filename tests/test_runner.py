"""Runs runner.py as a real process against a fake opkg and a fake traffic light page."""
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import unittest.mock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

RUNNER = Path(__file__).resolve().parent.parent / "src" / "ATVAutoUpdate" / "runner.py"

FAKE_OPKG = """#!/bin/sh
echo "$*" >> "$FAKE_DIR/calls"
case "$1" in
	update) echo "$FAKE_UPDATE_OUT"; exit "${FAKE_UPDATE_RC:-0}" ;;
	list-upgradable) cat "$FAKE_DIR/upgradable"; exit 0 ;;
	upgrade) [ "$2" = --download-only ] && exit "${FAKE_DOWNLOAD_RC:-0}"; cat > "$FAKE_DIR/stdin"; [ -e "$FAKE_DIR/installing" ] && cat "$FAKE_DIR/installing" > "$FAKE_DIR/marker_seen"; [ -e "$FAKE_DIR/left" ] && cp "$FAKE_DIR/left" "$FAKE_DIR/upgradable"; echo "Upgrading enigma2"; exit "${FAKE_UPGRADE_RC:-0}" ;;
	install) cp "$2" "$FAKE_DIR/installed"; exit "${FAKE_INSTALL_RC:-0}" ;;
	flag) [ "$2" = hold ] && exit "${FAKE_HOLD_RC:-0}"; exit 0 ;;
esac
exit 1
"""


class RunnerBase(unittest.TestCase):
	def setUp(self):
		self.dir = Path(tempfile.mkdtemp())
		opkg = self.dir / "opkg"
		opkg.write_text(FAKE_OPKG)
		opkg.chmod(0o755)
		(self.dir / "upgradable").write_text("enigma2 - 7.6+git1 - 7.6+git2\nopenatv-base - 1.0 - 1.1\n")
		self.setLight("gruen.png")

	def setLight(self, image):
		(self.dir / "ampel.html").write_text(f'<html><img src="/status/{image}"></html>')

	def run_runner(self, *args, **env):
		environment = dict(os.environ, FAKE_DIR=str(self.dir), ATVAU_OPKG=str(self.dir / "opkg"),
			ATVAU_AMPEL_URL=(self.dir / "ampel.html").as_uri(),  # No query: Python 3.13.18 takes it for part of the file name.
			ATVAU_LOG=str(self.dir / "log"), ATVAU_MIN_FREE_MB="1",
			ATVAU_INSTALLING=str(self.dir / "installing"), ATVAU_BUSYBOX_FLAG=str(self.dir / "busybox_flag"))
		environment.update(env)
		proc = subprocess.run([sys.executable, "-I", str(RUNNER), *args], capture_output=True, text=True, env=environment)
		self.assertEqual(proc.returncode, 0, proc.stderr)
		last = proc.stdout.strip().splitlines()[-1]
		self.assertTrue(last.startswith("RESULT "), proc.stdout)
		return json.loads(last[7:])

	def calls(self):
		path = self.dir / "calls"
		return path.read_text().split("\n")[:-1] if path.exists() else []


class RunnerTest(RunnerBase):
	def test_green_installs_updates(self):
		result = self.run_runner("run", "--box", "vuuno4kse")
		self.assertEqual(result["status"], "updated")
		self.assertEqual(result["packages"], ["enigma2 7.6+git1 -> 7.6+git2", "openatv-base 1.0 -> 1.1"])
		self.assertEqual(self.calls(), ["update", "list-upgradable", "upgrade --download-only", "upgrade"])
		self.assertTrue((self.dir / "stdin").read_text().startswith("N\n"))

	def test_red_and_yellow_block(self):
		for image, light in (("rot.png", "red"), ("gelb.png", "yellow")):
			self.setLight(image)
			result = self.run_runner("run", "--box", "vuuno4kse")
			self.assertEqual(result["status"], "blocked")
			self.assertIn(light, result["message"])
		self.assertEqual(self.calls(), [])

	def test_unknown_page_blocks(self):
		(self.dir / "ampel.html").write_text("maintenance")
		self.assertEqual(self.run_runner("run", "--box", "x")["status"], "blocked")

	def test_unreachable_light_blocks(self):
		result = self.run_runner("run", "--box", "x", ATVAU_AMPEL_URL="http://127.0.0.1:9/{box}")
		self.assertEqual(result["status"], "blocked")
		self.assertIn("unknown", result["message"])

	def test_dry_run_installs_nothing(self):
		result = self.run_runner("run", "--box", "x", "--dry-run")
		self.assertEqual(result["status"], "available")
		self.assertNotIn("upgrade", self.calls())

	def test_check_before_a_backup_is_no_test_run(self):
		result = self.run_runner("run", "--box", "x", "--check")
		self.assertEqual(result["status"], "available")
		self.assertNotIn("upgrade", self.calls())
		self.assertNotIn("test mode", (self.dir / "log").read_text())

	def test_nothing_to_do(self):
		(self.dir / "upgradable").write_text("")
		self.assertEqual(self.run_runner("run", "--box", "x")["status"], "uptodate")
		self.assertNotIn("upgrade", self.calls())

	def test_failed_extra_feed_still_continues(self):
		result = self.run_runner("run", "--box", "x", FAKE_UPDATE_RC="1", FAKE_UPDATE_OUT="Updated source 'openatv-all'.")
		self.assertEqual(result["status"], "updated")

	def test_failed_main_feed_installs_nothing(self):
		result = self.run_runner("run", "--box", "x", FAKE_UPDATE_RC="1", FAKE_UPDATE_OUT="Updated source 'openatv-private'.")
		self.assertEqual((result["status"], result["code"]), ("retry", "list_failed"))
		self.assertEqual(self.calls(), ["update"])

	def test_failed_download_installs_nothing(self):
		result = self.run_runner("run", "--box", "x", FAKE_DOWNLOAD_RC="1")
		self.assertEqual((result["status"], result["code"]), ("retry", "download_failed"))
		self.assertNotIn("upgrade", self.calls())
		self.assertFalse((self.dir / "installing").exists())

	def test_failed_upgrade_is_error(self):
		result = self.run_runner("run", "--box", "x", FAKE_UPGRADE_RC="255")
		self.assertEqual(result["status"], "error")

	def test_low_flash_is_error(self):
		result = self.run_runner("run", "--box", "x", ATVAU_MIN_FREE_MB=str(10 ** 9))
		self.assertEqual(result["status"], "error")
		self.assertNotIn("upgrade", self.calls())

	def test_the_tests_and_the_check_before_a_backup_see_a_full_flash(self):
		for flag in ("--dry-run", "--check"):
			result = self.run_runner("run", "--box", "x", flag, ATVAU_MIN_FREE_MB=str(10 ** 9))
			self.assertEqual(result["code"], "low_flash", flag)
		self.assertNotIn("upgrade", self.calls())

	def test_log_is_written(self):
		self.run_runner("run", "--box", "vuuno4kse")
		self.assertIn("Traffic light for vuuno4kse: green", (self.dir / "log").read_text())


class OpenATVRulesTest(RunnerBase):
	def setUp(self):
		super().setUp()
		(self.dir / "upgradable").write_text(
			"enigma2 - 1 - 2\n"
			"busybox - 1.36 - 1.37\n"
			"busybox-syslog - 1.36 - 1.37\n"
			"enigma2-plugin-settings-hans - 1 - 2\n"
			"kernel-module-foo - 1 - 2\n"
			"enigma2-plugin-picons-x - 1 - 2\n"
			"openatv-spinner - 1 - 2\n")

	def test_default_holds_everything_like_openatv(self):
		result = self.run_runner("run", "--box", "x")
		self.assertEqual(result["status"], "updated")
		calls = self.calls()
		self.assertEqual(calls[0:2], ["update", "list-upgradable"])
		held = "busybox busybox-syslog enigma2-plugin-settings-hans kernel-module-foo enigma2-plugin-picons-x openatv-spinner"
		self.assertEqual(calls[2:], [f"flag hold {held}", "upgrade --download-only", "upgrade", f"flag ok {held}"])
		self.assertEqual(result["packages"], ["enigma2 1 -> 2", "busybox 1.36 -> 1.37"])
		self.assertEqual((self.dir / "busybox_flag").read_text(), f"{self.dir / 'opkg'} install --force-reinstall busybox\n")

	def test_only_busybox_hold_when_overwrite_options_are_on(self):
		self.run_runner("run", "--box", "x", "--hold", "")
		self.assertEqual(self.calls()[2], "flag hold busybox busybox-syslog")

	def test_install_marker_only_during_upgrade(self):
		self.run_runner("run", "--box", "x")
		self.assertTrue((self.dir / "marker_seen").read_text().split()[-1].isdigit())
		self.assertFalse((self.dir / "installing").exists())

	def test_failed_hold_installs_nothing(self):
		result = self.run_runner("run", "--box", "x", FAKE_HOLD_RC="1")
		self.assertEqual((result["status"], result["code"], result["args"]), ("error", "hold_failed", [1]))  # Not "upgrade_failed": nothing was installed.
		self.assertNotIn("upgrade", self.calls())
		self.assertIn("flag ok", self.calls()[-1])
		self.assertFalse((self.dir / "busybox_flag").exists())

	def test_limit(self):
		result = self.run_runner("run", "--box", "x", "--limit", "0")
		self.assertEqual(result["code"], "too_many")
		self.assertEqual(result["args"], [1, 0])
		self.assertNotIn("upgrade", self.calls())

	def test_conffile_answer_follows_openatv(self):
		self.run_runner("run", "--box", "x", "--conffiles", "Y")
		self.assertTrue((self.dir / "stdin").read_text().startswith("Y\n"))

	def test_only_held_packages_is_up_to_date(self):
		(self.dir / "upgradable").write_text("enigma2-plugin-picons-x - 1 - 2\n")
		self.assertEqual(self.run_runner("run", "--box", "x")["status"], "uptodate")
		self.assertNotIn("upgrade", self.calls())

	def test_held_busybox_subpackages_are_not_an_update(self):
		(self.dir / "upgradable").write_text("busybox-syslog - 1.36 - 1.37\nbusybox-udhcpc - 1.36 - 1.37\n")
		self.assertEqual(self.run_runner("run", "--box", "x")["status"], "uptodate")
		self.assertFalse((self.dir / "busybox_flag").exists())

	def test_only_busybox_still_needs_restart(self):
		(self.dir / "upgradable").write_text("busybox - 1.36 - 1.37\n")
		result = self.run_runner("run", "--box", "x")
		self.assertEqual(result["status"], "updated")
		self.assertNotIn("upgrade", self.calls())
		self.assertTrue((self.dir / "busybox_flag").exists())


class FailedUpgradeTest(RunnerBase):
	def test_tells_whether_anything_was_installed(self):
		self.assertFalse(self.run_runner("run", "--box", "x", FAKE_UPGRADE_RC="255")["changed"])  # Both still wait.
		(self.dir / "left").write_text("openatv-base - 1.0 - 1.1\n")  # enigma2 made it, the other one failed.
		self.assertTrue(self.run_runner("run", "--box", "x", FAKE_UPGRADE_RC="255")["changed"])


class LogTest(unittest.TestCase):
	def runner(self, folder):
		spec = importlib.util.spec_from_file_location("runner", RUNNER)
		runner = importlib.util.module_from_spec(spec)
		spec.loader.exec_module(runner)
		runner.LOG_FILE = str(Path(folder) / "log")
		return runner

	def test_a_log_with_broken_characters_is_trimmed(self):
		with tempfile.TemporaryDirectory() as folder:
			runner = self.runner(folder)
			Path(runner.LOG_FILE).write_bytes(b"2026-12-16 03:00:00 Caf\xe9\n" * (runner.LOG_KEEP_LINES + 5))  # Not UTF-8.
			runner.trim_log()
			self.assertEqual(len(Path(runner.LOG_FILE).read_text().splitlines()), runner.LOG_KEEP_LINES)
			self.assertFalse(Path(runner.LOG_FILE + ".tmp").exists())

	def test_the_line_reaches_the_file_when_the_plugin_is_gone(self):
		class Closed:
			def write(self, text):
				raise BrokenPipeError

			def flush(self):
				raise BrokenPipeError

		with tempfile.TemporaryDirectory() as folder:
			runner = self.runner(folder)
			with unittest.mock.patch.object(sys, "stdout", Closed()):
				runner.log("Upgrade finished")
				runner.result("updated", "updated", "1 package(s) updated")  # Must not raise either.
			self.assertIn("Upgrade finished", Path(runner.LOG_FILE).read_text())


class TimeoutTest(unittest.TestCase):
	def test_hanging_opkg_is_a_normal_failure(self):
		spec = importlib.util.spec_from_file_location("runner", RUNNER)
		runner = importlib.util.module_from_spec(spec)
		spec.loader.exec_module(runner)
		with tempfile.TemporaryDirectory() as folder:
			runner.OPKG = str(Path(folder) / "opkg")
			Path(runner.OPKG).write_text("#!/bin/sh\nsleep 5\n")
			Path(runner.OPKG).chmod(0o755)
			rc, out = runner.opkg("upgrade", timeout=0.5)
		self.assertEqual(rc, 124)
		self.assertIn("opkg upgrade took longer than 0.5 s", out)


def serve_releases(files, latest="v1.2.0"):
	"""Acts like GitHub: /latest redirects to the tag page, the assets are plain files."""
	class Handler(BaseHTTPRequestHandler):
		def do_GET(self):
			if self.path == "/releases/latest":
				self.send_response(302)
				self.send_header("Location", f"/releases/tag/{latest}")
				self.end_headers()
			elif self.path.startswith("/releases/tag/") or self.path in files:
				self.send_response(200)
				self.end_headers()
				self.wfile.write(files.get(self.path, b""))
			else:
				self.send_error(404)

		def log_message(self, *args):
			pass

	server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
	threading.Thread(target=server.serve_forever, daemon=True).start()
	return server


class PluginUpdateTest(RunnerBase):
	NAME = "enigma2-plugin-extensions-atv-autoupdate_1.2.0_all.ipk"

	def setUp(self):
		super().setUp()
		package = b"package bytes"
		sums = f"{hashlib.sha256(package).hexdigest()}  {self.NAME}\n{'0' * 64}  atv-autoupdate.ipk\n".encode()
		self.files = {"/releases/download/v1.2.0/SHA256SUMS": sums, f"/releases/download/v1.2.0/{self.NAME}": package}
		self.serve()

	def serve(self, **options):
		self.server = serve_releases(self.files, **options)
		self.addCleanup(self.server.server_close)
		self.addCleanup(self.server.shutdown)
		self.releases = f"http://127.0.0.1:{self.server.server_port}/releases"

	def plugin(self, *args, **env):
		return self.run_runner("plugin", *args, ATVAU_RELEASES_URL=self.releases, **env)

	def test_a_newer_release_is_offered_not_installed(self):
		result = self.plugin("--current", "1.1.0")
		self.assertEqual((result["status"], result["code"], result["args"]), ("available", "plugin_available", ["1.2.0"]))
		self.assertEqual(self.calls(), [])

	def test_versions_compare_as_numbers(self):
		for current in ("1.2.0", "1.10.0"):
			result = self.plugin("--current", current, "--install")
			self.assertEqual((result["status"], result["code"]), ("uptodate", "plugin_latest"))
		self.assertEqual(self.calls(), [])

	def test_install_hands_the_checked_package_to_opkg(self):
		result = self.plugin("--current", "1.1.0", "--install")
		self.assertEqual((result["status"], result["args"]), ("updated", ["1.2.0"]))
		self.assertEqual(len(self.calls()), 1)
		self.assertRegex(self.calls()[0], f"^install /.*/{self.NAME}$")
		self.assertEqual((self.dir / "installed").read_bytes(), b"package bytes")

	def test_a_wrong_checksum_installs_nothing(self):
		self.files[f"/releases/download/v1.2.0/{self.NAME}"] = b"tampered"
		self.assertEqual(self.plugin("--current", "1.1.0", "--install")["code"], "plugin_bad_checksum")
		self.assertEqual(self.calls(), [])

	def test_a_package_missing_from_the_list_installs_nothing(self):
		self.files["/releases/download/v1.2.0/SHA256SUMS"] = f"{'0' * 64}  atv-autoupdate.ipk\n".encode()
		self.assertEqual(self.plugin("--current", "1.1.0", "--install")["code"], "plugin_bad_checksum")
		self.assertEqual(self.calls(), [])

	def test_a_missing_download_installs_nothing(self):
		del self.files[f"/releases/download/v1.2.0/{self.NAME}"]
		self.assertEqual(self.plugin("--current", "1.1.0", "--install")["code"], "plugin_download_failed")
		self.assertEqual(self.calls(), [])

	def test_a_failing_opkg_is_reported(self):
		result = self.plugin("--current", "1.1.0", "--install", FAKE_INSTALL_RC="2")
		self.assertEqual((result["code"], result["args"]), ("plugin_install_failed", [2]))

	def test_no_connection(self):
		result = self.run_runner("plugin", "--current", "1.1.0", ATVAU_RELEASES_URL="http://127.0.0.1:9/releases")
		self.assertEqual(result["code"], "plugin_check_failed")

	def test_an_odd_release_name_is_never_used(self):
		self.serve(latest="v1.2")
		self.assertEqual(self.plugin("--current", "1.1.0", "--install")["code"], "plugin_check_failed")
		self.assertEqual(self.calls(), [])


if __name__ == "__main__":
	unittest.main()
