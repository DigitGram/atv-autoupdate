"""Tests the plugin's decisions against small stand-ins for the Enigma2 modules.

These stand-ins only cover what plugin.py touches. They prove the logic, not the
integration: that still needs a real receiver.
"""
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from datetime import datetime
from pathlib import Path
from time import localtime
from unittest import mock
from xml.etree.ElementTree import parse


def module(name, **attrs):
	mod = types.ModuleType(name)
	mod.__dict__.update(attrs)
	sys.modules[name] = mod
	parent, _, child = name.rpartition(".")
	if parent:
		setattr(sys.modules[parent], child, mod)
	return mod


class Timer:
	def __init__(self):
		self.callback = []
		self.running = False

	def start(self, ms, single=True):
		self.running = True

	def stop(self):
		self.running = False

	def fire(self):
		for function in list(self.callback):
			function()


class ActionMapInstance:
	def __init__(self):
		self.bound = []

	def bindAction(self, context, prio, function):
		self.bound.append(function)

	def unbindAction(self, context, function):
		self.bound.remove(function)


class StreamServer:
	clients = []

	def getConnectedClients(self):
		return self.clients


ACTION_MAP = ActionMapInstance()
POPUPS = []
DESKTOP_WIDTH = 1280
STREAM_SERVER = StreamServer()
CEC = types.SimpleNamespace(tv_skip_messages=False)
PLUGIN_LIST = types.SimpleNamespace(firstRun=True)
STB = types.SimpleNamespace(wasTimerWakeup=None)
INFOBAR = types.SimpleNamespace(instance=None)


class Value:
	def __init__(self, default=None, choices=None, **kwargs):
		self.value = self.default = default

	def save(self):
		pass


class Selection(Value):
	"""As openATV's ConfigSelection: a saved value that is no choice turns into the first one."""
	saved_value = None

	def __init__(self, default=None, choices=None, **kwargs):
		super().__init__(default)
		self.setChoices(choices or [], default)

	def setChoices(self, choices, default=None):
		self.choices = [choice[0] if isinstance(choice, tuple) else choice for choice in choices]

	def load(self):
		if self.saved_value is None:
			self.value = self.default
		else:
			self.value = self.saved_value if self.saved_value in self.choices else self.choices[0]


class Clock(Value):
	def __init__(self, default):
		t = localtime(default)
		self.value = self.default = [t.tm_hour, t.tm_min]


class Section:
	def dict(self):
		return self.__dict__


class StandbyScreen:
	def __init__(self, *args, **kwargs):
		pass


class TryQuit:
	pass


class Job:
	"""The parts of openATV's Components.Task.Job the plugin relies on."""
	NOT_STARTED, IN_PROGRESS, FINISHED, FAILED = range(4)

	def __init__(self, name):
		self.name, self.tasks, self.callback, self.status = name, [], None, self.NOT_STARTED


class Jobs:
	def __init__(self):
		self.pending = []  # Jobs of openATV or other plugins, set by a test.
		self.active_job = None
		self.active_jobs = []

	def AddJob(self, job):
		self.active_jobs.append(job)
		self.kick()

	def kick(self):
		if self.active_job is None and self.active_jobs:
			self.active_job = self.active_jobs.pop(0)
			self.active_job.start(self.jobDone)

	def jobDone(self, job, task, problems):
		self.active_job = None
		self.kick()

	def getPendingJobs(self):
		return self.pending + ([self.active_job] if self.active_job else []) + self.active_jobs


def install_stubs():
	module("enigma", getDesktop=lambda screen: types.SimpleNamespace(size=lambda: types.SimpleNamespace(width=lambda: DESKTOP_WIDTH)), eTimer=Timer, eActionMap=types.SimpleNamespace(getInstance=lambda: ACTION_MAP), eStreamServer=types.SimpleNamespace(getInstance=lambda: STREAM_SERVER))
	config = Section()
	config.plugins = Section()
	config.hdmicec = types.SimpleNamespace(handle_deepstandby_events=types.SimpleNamespace(value=True), control_receiver_wakeup=types.SimpleNamespace(value=True))
	config.workaround = types.SimpleNamespace(deeprecord=types.SimpleNamespace(value=False))
	config.misc = types.SimpleNamespace(nextWakeup=types.SimpleNamespace(value="0,-1,-1,0,0,-1,0"))
	module("Screens")
	module("Screens.Standby", inStandby=None, inTryQuitMainloop=False, QUIT_SHUTDOWN=1, QUIT_REBOOT=2, QUIT_RESTART=3, Standby=StandbyScreen, TryQuitMainloop=TryQuit)
	module("Screens.MessageBox", MessageBox=types.SimpleNamespace(TYPE_WARNING=2, TYPE_YESNO=1, TYPE_INFO=1))
	module("Screens.InfoBar", InfoBar=INFOBAR)
	module("Screens.Screen", Screen=type("Screen", (), {}))
	module("Screens.Setup", Setup=type("Setup", (), {}))
	module("Components")
	module("Components.ActionMap", ActionMap=object)
	module("Components.config", ConfigClock=Clock, ConfigSelection=Selection, ConfigSubsection=Section, ConfigYesNo=Value, config=config, configfile=mock.Mock(), getConfigListEntry=lambda *a: a)
	module("Components.ConfigList", ConfigListScreen=type("ConfigListScreen", (), {}))
	module("Components.Console", Console=FakeConsole)
	module("Components.HdmiCec", hdmi_cec=types.SimpleNamespace(instance=CEC))
	module("Components.Label", Label=object)
	module("Components.PluginComponent", plugins=PLUGIN_LIST)
	module("Components.ScrollLabel", ScrollLabel=object)
	module("Components.Sources")
	module("Components.Sources.StaticText", StaticText=object)
	module("Components.SystemInfo", BoxInfo=types.SimpleNamespace(getItem=lambda key, default=None: {"BoxName": "vuuno4kse", "UpdateLimit": 200, "distro": "openatv", "displaybrand": "Vu+", "displaymodel": "Uno4K SE", "displaydistro": "OpenATV", "imageversion": "7.6.0"}.get(key, default)))
	module("Components.Task", Job=Job, job_manager=Jobs())
	module("Plugins")
	module("Plugins.Plugin", PluginDescriptor=FakeDescriptor)
	module("Tools")
	sys.modules["Tools"].StbHardware = STB
	sys.modules["Tools.StbHardware"] = STB
	module("Tools.Notifications", AddPopup=lambda *args: POPUPS.append(args))
	module("Tools.Directories", SCOPE_PLUGINS=0, resolveFilename=lambda scope, path: "/nonexistent/" + path)


class FakeDescriptor:
	WHERE_AUTOSTART = 6
	WHERE_SESSIONSTART = 8
	WHERE_PLUGINMENU = 3

	def __init__(self, **kwargs):
		pass


class FakeConsole:
	def __init__(self):
		self.calls = []

	def ePopen(self, command, callback=None, extra_args=None):
		self.calls.append((command, callback, extra_args))

	def answer(self, status, message="msg", packages=(), **more):
		command, callback, extra = self.calls.pop(0)
		callback("noise\nRESULT " + json.dumps({"status": status, "message": message, "packages": list(packages), **more}) + "\n", 0, extra)
		return command


install_stubs()
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import ATVAutoUpdate.plugin as plugin  # noqa: E402
from test_runner import RunnerBase  # noqa: E402

Standby = sys.modules["Screens.Standby"]
WED_0310 = datetime(2026, 12, 16, 3, 10).timestamp()  # Wednesday, default slot is Wednesday 03:00.
SLOT = datetime(2026, 12, 16, 3, 0).timestamp()


class Session:
	def __init__(self, wakeuptyp=0, timertime=-1):
		self.opened = []
		self.asked = []
		self.in_exec = True
		self.current_dialog = types.SimpleNamespace(ALLOW_SUSPEND=True)
		self.nav = types.SimpleNamespace(
			wakeuptyp=wakeuptyp, timertime=timertime, skipWakeup=False,
			getRecordings=lambda: self.recordings,
			RecordTimer=types.SimpleNamespace(getNextRecordingTime=lambda: self.nextRecording, getNextZapTime=lambda: self.nextZap))
		self.recordings = []
		self.nextRecording = -1
		self.nextZap = -1

	def open(self, screen, *args, **kwargs):
		self.opened.append((screen, kwargs.get("retvalue")))

	def openWithCallback(self, callback, screen, text, kind):
		self.asked.append((callback, text))


class PluginTest(unittest.TestCase):
	def setUp(self):
		folder = Path(tempfile.mkdtemp())
		for name in ("STATE_FILE", "REBOOT_FLAG", "LOG_FILE", "INSTALLING_FLAG", "DEEP_FLAG", "FP_WAKEUP"):
			mock.patch.object(plugin, name, str(folder / name.lower())).start()
		self.addCleanup(mock.patch.stopall)
		self.now = WED_0310
		mock.patch.object(plugin, "time", lambda: self.now).start()
		mock.patch.object(plugin, "snapshot", lambda errors, now: {"time": now, "services": ["oscam"]}).start()  # Not this computer.
		mock.patch.object(plugin, "monotonic", lambda: self.now).start()
		plugin.cfg.enabled.value = True
		plugin.cfg.days.value = "custom"
		for key in plugin.DAY_KEYS:
			getattr(plugin.cfg, key).value = key == "wed"
		plugin.cfg.time.value = [3, 0]
		plugin.cfg.window.value = "3"
		plugin.cfg.reboot.value = True
		plugin.cfg.wakeup.value = False
		plugin.cfg.notice.value = True
		POPUPS.clear()
		plugin.cfg.dryrun.value = False
		Standby.inStandby = object()
		Standby.inTryQuitMainloop = False
		ACTION_MAP.bound.clear()
		STREAM_SERVER.clients = []
		CEC.tv_skip_messages = False
		STB.wasTimerWakeup = None
		plugin.config.hdmicec.handle_deepstandby_events.value = True
		plugin.config.hdmicec.control_receiver_wakeup.value = True
		plugin.receiverWakeup = None
		plugin.job_manager.__init__()
		plugin.config.workaround.deeprecord.value = False
		PLUGIN_LIST.firstRun = True
		INFOBAR.instance = None
		plugin.updater = None
		plugin.config.misc.nextWakeup.value = "0,-1,-1,0,0,-1,0"

	def make(self, session=None):
		self.session = session or Session()
		updater = plugin.AutoUpdater(self.session)
		updater.console = FakeConsole()
		return updater

	def test_update_then_reboot_into_standby(self):
		updater = self.make()
		updater.tick()
		command = updater.console.answer("updated", "2 package(s) updated", ["a 1 -> 2"])
		self.assertIn("--box vuuno4kse", command)
		self.assertNotIn("--dry-run", command)
		self.assertEqual(self.session.opened, [(TryQuit, 2)])
		self.assertTrue(Path(plugin.REBOOT_FLAG).exists())
		self.assertEqual(plugin.loadState()["lastSlot"], SLOT)
		# After the reboot: flag is gone and the box is sent back to standby.
		Standby.inStandby = None
		after = self.make()
		self.assertFalse(Path(plugin.REBOOT_FLAG).exists())
		self.assertTrue(self.session.nav.skipWakeup)
		after.enforceTimer.fire()
		self.assertEqual(self.session.opened, [(StandbyScreen, None)])
		# Same slot is not run again.
		Standby.inStandby = object()
		after.tick()
		self.assertEqual(after.console.calls, [])

	def test_waits_while_in_use(self):
		Standby.inStandby = None
		updater = self.make()
		updater.tick()
		self.assertEqual(updater.console.calls, [])
		self.assertEqual(updater.lastBlock["code"], "in_use")
		Standby.inStandby = object()
		updater.tick()
		self.assertEqual(len(updater.console.calls), 1)

	def test_waits_for_recordings_streams_and_jobs(self):
		updater = self.make()
		self.session.recordings = ["rec"]
		self.assertEqual(updater.blockReason(), "recording")
		self.session.recordings = []
		self.session.nextRecording = self.now + 20 * 60
		self.assertEqual(updater.blockReason(), "recording_soon")
		self.session.nextRecording = self.now + 2 * 3600
		STREAM_SERVER.clients = [("::ffff:192.168.1.20", 1, "ref")]
		self.assertEqual(updater.blockReason(), "streaming")
		STREAM_SERVER.clients = [("::ffff:127.0.0.1", 1, "ref")]
		self.assertEqual(updater.blockReason(), "")

	def test_red_light_retries_then_gives_up(self):
		updater = self.make()
		updater.tick()
		updater.console.answer("blocked", "Feed traffic light is red")
		self.assertNotIn("lastSlot", plugin.loadState())
		self.now += 10 * 60
		updater.tick()
		self.assertEqual(updater.console.calls, [])  # Not before 30 minutes.
		self.now += 25 * 60
		updater.tick()
		updater.console.answer("blocked", "Feed traffic light is red")
		self.now = SLOT + 3 * 3600 + 60  # Window closed.
		updater.tick()
		state = plugin.loadState()
		self.assertEqual(state["lastSlot"], SLOT)
		self.assertEqual(state["lastResult"]["status"], "skipped")
		self.assertIn("red", state["lastResult"]["message"])
		self.assertEqual(updater.console.calls, [])
		self.assertFalse(plugin.loadState().get("notice"))  # A red light is no problem for the parents.

	def test_no_reboot_when_switched_off_or_nothing_new(self):
		plugin.cfg.reboot.value = False
		updater = self.make()
		updater.tick()
		updater.console.answer("updated")
		self.assertEqual(self.session.opened, [])
		plugin.cfg.reboot.value = True
		self.now += 7 * 86400
		updater.tick()
		updater.console.answer("uptodate")
		self.assertEqual(self.session.opened, [])

	def test_reboot_waits_until_standby(self):
		updater = self.make()
		updater.tick()
		Standby.inStandby = None  # Someone switched on while opkg was running.
		updater.console.answer("updated")
		self.assertEqual(self.session.opened, [])
		Standby.inStandby = object()
		updater.tick()
		self.assertEqual(self.session.opened, [(TryQuit, 2)])

	def test_error_notifies_and_does_not_reboot(self):
		updater = self.make()
		updater.tick()
		updater.console.answer("error", "opkg upgrade failed (exit 255)")
		self.assertEqual(self.session.opened, [])
		updater.tick()
		self.assertEqual(POPUPS, [])  # Not while the box is in standby.
		Standby.inStandby = None
		updater.tick()
		self.assertEqual(len(POPUPS), 1)
		self.assertIn("opkg upgrade failed (exit 255)", POPUPS[0][0])
		updater.tick()
		self.assertEqual(len(POPUPS), 1)  # Only once.

	def test_notice_can_be_switched_off(self):
		plugin.cfg.notice.value = False
		updater = self.make()
		updater.tick()
		updater.console.answer("error", "boom")
		Standby.inStandby = None
		updater.tick()
		self.assertEqual(POPUPS, [])

	def test_wakeup_from_deep_standby_and_back(self):
		plugin.cfg.wakeup.value = True
		self.now = SLOT - 600
		planned = plugin.wakeupTime()
		self.assertEqual(planned, int(SLOT))
		self.now = SLOT - 240
		Standby.inStandby = None
		updater = self.make(Session(wakeuptyp=3, timertime=planned))
		self.assertTrue(updater.wokeForUpdate)
		updater.enforceTimer.fire()
		self.assertEqual(self.session.opened, [(StandbyScreen, None)])
		Standby.inStandby = object()
		self.now = SLOT + 60
		updater.enforceUntil = 0
		updater.enforceTimer.fire()  # Enforcing ends.
		updater.tick()
		updater.console.answer("updated")
		self.assertEqual(self.session.opened[-1], (TryQuit, 1))  # Deep standby, no reboot.
		self.assertFalse(Path(plugin.REBOOT_FLAG).exists())

	def test_wakeup_with_nothing_new_switches_off(self):
		plugin.cfg.wakeup.value = True
		self.now = SLOT - 600
		planned = plugin.wakeupTime()
		self.now = SLOT + 30
		updater = self.make(Session(wakeuptyp=3, timertime=planned))
		updater.enforcing = False
		updater.tick()
		updater.console.answer("uptodate")
		updater.tick()
		self.assertEqual(self.session.opened[-1], (TryQuit, 1))

	def test_key_press_keeps_box_on(self):
		plugin.cfg.wakeup.value = True
		self.now = SLOT - 600
		planned = plugin.wakeupTime()
		self.now = SLOT - 240
		updater = self.make(Session(wakeuptyp=3, timertime=planned))
		updater.keyListener(116, 0)
		updater.enforceTimer.fire()
		self.assertFalse(updater.wokeForUpdate)
		self.assertEqual(ACTION_MAP.bound, [])
		self.now = SLOT + 3 * 3600 + 60
		updater.tick()
		self.assertNotIn((TryQuit, 1), self.session.opened)

	def test_other_plugin_wakeup_is_not_ours(self):
		plugin.cfg.wakeup.value = True
		self.now = SLOT - 600
		plugin.wakeupTime()
		updater = self.make(Session(wakeuptyp=3, timertime=int(SLOT) + 7200))
		self.assertFalse(updater.wokeForUpdate)

	def test_tv_stays_off_after_our_reboot(self):
		Path(plugin.REBOOT_FLAG).write_text("1")
		plugin.Plugins()
		self.assertTrue(CEC.tv_skip_messages)  # Set before Navigation sends "on" ...
		CEC.tv_skip_messages = False  # ... which uses it up, like openATV does.
		Standby.inStandby = None
		updater = self.make()
		updater.enforceTimer.fire()
		self.assertEqual(self.session.opened, [(StandbyScreen, None)])
		self.assertTrue(CEC.tv_skip_messages)  # No "off" either: someone may watch another input.
		Standby.inStandby = object()
		updater.enforceUntil = 0
		updater.enforceTimer.fire()
		self.assertFalse(CEC.tv_skip_messages)  # The next switch-on by hand wakes the TV again.

	def test_tv_stays_off_after_our_wakeup(self):
		plugin.cfg.wakeup.value = True
		self.now = SLOT - 600
		planned = plugin.wakeupTime()
		self.now = SLOT - 120
		plugin.config.misc.nextWakeup.value = f"0,{planned - 300},{planned},3,0,-1,0"
		plugin.Plugins()
		self.assertFalse(CEC.tv_skip_messages)  # Not started from deep standby.
		Path(plugin.DEEP_FLAG).write_text("")
		plugin.Plugins()
		self.assertTrue(CEC.tv_skip_messages)

	def test_normal_start_wakes_the_tv(self):
		Path(plugin.DEEP_FLAG).write_text("")
		for wakeup in ("0,-1,-1,0,0,-1,0", "", "broken"):
			plugin.config.misc.nextWakeup.value = wakeup
			plugin.Plugins()
			self.assertFalse(CEC.tv_skip_messages)

	def wake(self, at, woken=None):
		"""A start from deep standby with our wakeup time, the clock showing `at`. Returns whether it counts as ours."""
		plugin.cfg.wakeup.value = True
		self.now = SLOT - 600
		planned = plugin.wakeupTime()
		self.now = at
		STB.wasTimerWakeup = woken
		return plugin.isOurWakeup(3, planned)

	def test_wakeup_asks_the_front_panel(self):
		self.assertTrue(self.wake(SLOT - 120, woken=True))
		self.assertFalse(self.wake(SLOT - 120, woken=False))  # Switched on by hand shortly before.
		self.assertTrue(self.wake(1000, woken=True))  # The clock is not set yet.
		self.assertFalse(self.wake(1000))  # ... and the box cannot say why it started.
		self.assertFalse(self.wake(SLOT + 86400, woken=True))  # A flag that never clears does not count days later.
		Path(plugin.FP_WAKEUP).write_text("0\n")
		self.assertFalse(self.wake(SLOT - 120))  # Before openATV has read it.
		plugin.config.workaround.deeprecord.value = True
		self.assertTrue(self.wake(SLOT - 120))  # openATV does not trust this box's flag.

	def test_back_to_deep_standby_leaves_the_tv_alone_and_waits_for_recordings(self):
		updater = self.make()
		updater.wokeForUpdate = True
		self.session.recordings = ["rec"]
		updater.backToDeepStandby()
		self.assertEqual(self.session.opened, [])
		self.assertTrue(plugin.config.hdmicec.handle_deepstandby_events.value)
		self.session.recordings = []
		updater.backToDeepStandby()
		self.assertEqual(self.session.opened, [(TryQuit, 1)])
		self.assertFalse(plugin.config.hdmicec.handle_deepstandby_events.value)

	def test_waits_for_a_shutdown_timer(self):
		updater = self.make()
		timer = types.SimpleNamespace(timerType=4, disabled=False, begin=self.now + 600, end=self.now + 900)
		self.session.nav.Scheduler = types.SimpleNamespace(timer_list=[timer])
		self.assertEqual(updater.blockReason(), "shutdown_timer")
		for change in ({"disabled": True}, {"begin": self.now + 5 * 3600}, {"begin": self.now - 60, "end": self.now - 30}, {"timerType": 3}):
			timer.__dict__.update(disabled=False, begin=self.now + 600, end=self.now + 900, timerType=4)
			timer.__dict__.update(change)
			self.assertEqual(updater.blockReason(), "", change)

	def test_waits_for_a_shutdown_timer_that_is_already_running(self):
		updater = self.make()
		timer = types.SimpleNamespace(timerType=4, disabled=False, begin=self.now - 7200, end=self.now + 3 * 3600)  # Auto deep standby 01:10 to 06:10.
		self.session.nav.Scheduler = types.SimpleNamespace(timer_list=[timer])
		self.assertEqual(updater.blockReason(), "shutdown_timer")

	def test_shutdown_timers_of_openatv_7_6_are_seen_too(self):
		updater = self.make()
		timer = types.SimpleNamespace(timerType=6, disabled=False, begin=self.now + 600, end=self.now + 900)
		self.session.nav.PowerTimer = types.SimpleNamespace(timer_list=[timer])  # Its name before 8.0.
		self.assertEqual(updater.blockReason(), "shutdown_timer")

	def test_no_flag_means_no_restart_and_no_crash(self):
		updater = self.make()
		updater.tick()
		with mock.patch.object(plugin, "REBOOT_FLAG", "/nonexistent/folder/flag"):
			updater.console.answer("updated", "1 package(s) updated", ["a 1 -> 2"])  # Raised an OSError in the GUI before.
		self.assertEqual(self.session.opened, [])  # A restart without the flag would start active and switch the TV on.
		self.assertFalse(updater.rebootPending)
		self.assertEqual(plugin.describe(plugin.loadState()["notice"]), "The receiver was not restarted after the update. Please restart it yourself.")

	def test_a_half_written_restart_flag_is_removed(self):
		updater = self.make()
		updater.tick()
		real = open

		def full(path, mode="r", *args, **kwargs):
			if path == plugin.REBOOT_FLAG:
				real(path, "w").close()  # Created, but nothing fits in.
				raise OSError(28, "No space left on device")
			return real(path, mode, *args, **kwargs)

		with mock.patch("builtins.open", full):
			updater.console.answer("updated", "1 package(s) updated")
		self.assertFalse(Path(plugin.REBOOT_FLAG).exists())

	def test_a_partly_failed_upgrade_restarts_as_well(self):
		updater = self.make()
		updater.tick()
		updater.console.answer("error", "opkg upgrade failed (exit 255)", code="upgrade_failed", args=[255])
		self.assertEqual(self.session.opened, [(TryQuit, 2)])
		self.assertEqual(plugin.loadState()["lastResult"]["code"], "upgrade_failed")

	def test_a_failed_upgrade_that_installed_nothing_does_not_restart(self):
		updater = self.make()
		updater.tick()
		updater.console.answer("error", "opkg upgrade failed (exit 255)", code="upgrade_failed", args=[255], changed=False)
		self.assertEqual(self.session.opened, [])  # Or a package that fails for good restarts the box every night.
		self.assertIsNone(plugin.loadState()["selfcheck"])

	def test_other_errors_do_not_restart(self):
		for code in ("hold_failed", "low_flash", "too_many", "backup_failed"):
			plugin.updateState(lastSlot=0)
			updater = self.make()
			updater.tick()
			updater.console.answer("error", "msg", code=code, args=[1])
			self.assertEqual(self.session.opened, [], code)

	def test_a_crash_during_the_night_install_goes_back_to_standby(self):
		plugin.updateState(unattended=True)
		Path(plugin.INSTALLING_FLAG).write_text("999999")  # The runner is gone with the GUI.
		self.assertTrue(plugin.startedByUs())  # Before Navigation exists: no CEC messages.
		Standby.inStandby = None  # The GUI came back active.
		updater = self.make()
		self.assertTrue(updater.enforcing)
		self.assertTrue(self.session.nav.skipWakeup)
		self.assertEqual(plugin.loadState()["notice"]["code"], "interrupted")
		updater.enforceTimer.fire()
		self.assertEqual(self.session.opened, [(StandbyScreen, None)])

	def test_a_crash_during_a_manual_update_leaves_the_receiver_on(self):
		plugin.updateState(unattended=False)
		Path(plugin.INSTALLING_FLAG).write_text("999999")
		self.assertFalse(plugin.startedByUs())
		Standby.inStandby = None
		updater = self.make()
		self.assertFalse(updater.enforcing)

	def test_an_old_installing_flag_is_a_power_cut_not_a_crash(self):
		plugin.updateState(unattended=True)
		Path(plugin.INSTALLING_FLAG).write_text("999999")
		os.utime(plugin.INSTALLING_FLAG, (self.now - 6 * 3600, self.now - 6 * 3600))
		self.assertFalse(plugin.startedByUs())

	def test_the_update_that_outlived_a_crash_ends_with_a_restart(self):
		runner = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "runner.py"])
		self.addCleanup(runner.wait)
		self.addCleanup(runner.kill)
		plugin.updateState(unattended=True, lastSlot=SLOT)
		Path(plugin.INSTALLING_FLAG).write_text(str(runner.pid))
		while b"runner.py" not in Path(f"/proc/{runner.pid}/cmdline").read_bytes():
			pass
		Standby.inStandby = None
		updater = self.make()
		self.assertTrue(updater.enforcing)
		Standby.inStandby = object()
		updater.tick()
		self.assertEqual(self.session.opened, [])  # Still installing.
		runner.kill()
		runner.wait()
		updater.tick()
		self.assertEqual(self.session.opened, [(TryQuit, 2)])
		self.assertTrue(Path(plugin.REBOOT_FLAG).exists())

	def test_a_start_that_was_not_ours_gives_the_cec_hold_back(self):
		CEC.tv_skip_messages = True  # Plugins() guessed that the start was ours, bootCheck() knows better.
		plugin.holdReceiver(True)
		self.assertFalse(plugin.config.hdmicec.control_receiver_wakeup.value)
		self.make()
		self.assertFalse(CEC.tv_skip_messages)
		self.assertTrue(plugin.config.hdmicec.control_receiver_wakeup.value)

	def test_an_unset_clock_after_the_wakeup_does_not_end_the_night(self):
		plugin.cfg.wakeup.value = True
		self.now = SLOT - 240
		planned = plugin.wakeupTime()
		self.now = 1000  # The box woke up, but nobody has set its clock yet.
		STB.wasTimerWakeup = True  # The front panel says a timer did it.
		self.assertEqual(plugin.wakeupTime(), -1)  # Nothing is planned for 1970 either.
		updater = self.make(Session(wakeuptyp=3, timertime=planned))
		self.assertTrue(updater.wokeForUpdate)
		updater.enforcing = False
		updater.tick()
		self.assertEqual(self.session.opened, [])
		self.now += plugin.CLOCK_WAIT_SECONDS - 1
		updater.tick()
		self.assertEqual(self.session.opened, [])
		self.now = SLOT  # The clock was set.
		updater.tick()
		self.assertEqual(len(updater.console.calls), 1)  # The update starts.

	def test_a_clock_that_never_comes_ends_in_deep_standby(self):
		plugin.cfg.wakeup.value = True
		self.now = SLOT - 240
		planned = plugin.wakeupTime()
		self.now = 1000
		STB.wasTimerWakeup = True
		updater = self.make(Session(wakeuptyp=3, timertime=planned))
		updater.enforcing = False
		self.now += plugin.CLOCK_WAIT_SECONDS + 1
		updater.tick()
		self.assertEqual(self.session.opened, [(TryQuit, 1)])

	def test_the_log_with_broken_characters_still_opens(self):
		Path(plugin.LOG_FILE).write_bytes("2026-12-16 03:00:01 Caf\u00e9\n".encode("latin-1"))
		with mock.patch.object(plugin, "LOG_FILE", plugin.LOG_FILE):
			self.assertEqual(len(plugin.readLog()), 1)

	def test_no_wakeup_for_a_removed_plugin(self):
		plugin.cfg.wakeup.value = True
		with mock.patch.object(plugin, "RUNNER", "/nonexistent/runner.py"):
			self.assertEqual(plugin.wakeupTime(), -1)

	def test_update_that_outlived_a_gui_restart(self):
		runner = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", "runner.py"])
		self.addCleanup(runner.wait)
		self.addCleanup(runner.kill)
		Path(plugin.INSTALLING_FLAG).write_text(str(runner.pid))
		while b"runner.py" not in Path(f"/proc/{runner.pid}/cmdline").read_bytes():
			pass
		updater = self.make()
		self.assertTrue(Path(plugin.INSTALLING_FLAG).exists())
		self.assertFalse(plugin.loadState().get("notice"))  # Not interrupted.
		updater.tick()
		self.assertEqual(updater.console.calls, [])  # No second run next to it.
		self.assertEqual(updater.lastBlock["code"], "updating")
		runner.kill()
		runner.wait()
		self.make()
		self.assertEqual(plugin.loadState()["notice"]["code"], "interrupted")

	def test_switching_on_later_keeps_the_box_on(self):
		updater = self.make()
		updater.wokeForUpdate = True
		Standby.inStandby = None
		updater.tick()
		self.assertFalse(updater.wokeForUpdate)

	def test_unset_clock_starts_no_stale_count(self):
		self.now = 1000
		self.make().checkStale(self.now)
		self.assertFalse(plugin.loadState().get("enabledSince"))

	def test_receiver_wakeup_is_held_until_standby(self):
		Path(plugin.REBOOT_FLAG).write_text("")
		plugin.Plugins()
		setting = plugin.config.hdmicec.control_receiver_wakeup
		self.assertFalse(setting.value)
		updater = self.make()
		Standby.inStandby = None
		updater.enforceStandby()
		self.assertFalse(setting.value)  # Not there yet.
		Standby.inStandby = object()
		updater.enforceStandby()
		self.assertTrue(setting.value)

	def test_a_run_is_listed_as_a_background_job(self):
		updater = self.make()
		updater.tick()
		self.assertEqual([job.name for job in plugin.job_manager.getPendingJobs()], ["ATV AutoUpdate"])
		updater.console.answer("uptodate", "No updates available")
		self.assertEqual(plugin.job_manager.getPendingJobs(), [])

		other = Job("Cut a recording")
		other.start = lambda callback: None
		plugin.job_manager.AddJob(other)
		updater.startRun(SLOT, dryRun=False)  # From the menu: it queues behind the other job.
		self.assertEqual(len(plugin.job_manager.getPendingJobs()), 2)
		updater.console.answer("uptodate", "No updates available")
		self.assertEqual(plugin.job_manager.getPendingJobs(), [other])

	def test_box_without_cec(self):
		Path(plugin.REBOOT_FLAG).write_text("1")
		with mock.patch.dict(sys.modules, {"Components.HdmiCec": None}):
			self.assertEqual(len(plugin.Plugins()), 3)

	def test_wakeup_off_returns_minus_one(self):
		self.assertEqual(plugin.wakeupTime(), -1)

	def test_dry_run_flag(self):
		plugin.cfg.dryrun.value = True
		updater = self.make()
		updater.tick()
		self.assertIn("--dry-run", updater.console.calls[0][0])
		updater.console.answer("available", "2 update(s) available", ["a", "b"])
		self.assertEqual(self.session.opened, [])

	def test_helper_without_result_is_error(self):
		result = plugin.parseResult("Traceback ...")
		self.assertEqual(result["status"], "error")
		self.assertEqual(plugin.describe(result), "The update helper gave no answer.")

	def test_describe(self):
		d = plugin.describe
		self.assertEqual(d({"code": "light", "args": ["red"]}), "Feed traffic light: red.")
		self.assertEqual(d({"code": "light", "args": ["unknown"]}), "The feed traffic light could not be read.")
		self.assertEqual(d({"code": "updated", "args": [1]}), "1 package updated.")
		self.assertEqual(d({"code": "updated", "args": [3]}), "3 packages updated.")
		self.assertEqual(d({"code": "upgrade_failed", "args": [255]}), "Installing the updates failed (opkg exit code 255).")
		self.assertEqual(d({"code": "skipped", "reason": {"code": "in_use"}}), "No update in the time window. The receiver is in use.")
		self.assertEqual(d({"code": "plugin_latest", "args": ["1.2.0"]}), "ATV AutoUpdate 1.2.0 is the newest version.")
		self.assertEqual(d({"code": "plugin_available", "args": ["1.3.0"]}), "Version 1.3.0 is available.")
		self.assertEqual(d({"code": "plugin_install_failed", "args": [255]}), "Installing the new version failed (opkg exit code 255).")
		self.assertEqual(d({"code": "plugin_bad_checksum"}), "The download does not match its checksum, so nothing was installed.")
		self.assertEqual(d({"message": "fallback"}), "fallback")

	def test_skipped_result_keeps_reason(self):
		Standby.inStandby = None
		updater = self.make()
		updater.tick()
		self.now = SLOT + 3 * 3600 + 60
		updater.tick()
		result = plugin.loadState()["lastResult"]
		self.assertEqual(plugin.describe(result), "No update in the time window. The receiver is in use.")


	def test_zap_timer_blocks(self):
		updater = self.make()
		self.session.nextZap = self.now + 10 * 60
		self.assertEqual(updater.blockReason(), "zap_soon")
		self.session.nextZap = self.now + 3 * 3600
		self.assertEqual(updater.blockReason(), "")

	def test_openatv_rules_are_passed_to_the_helper(self):
		updater = self.make()
		updater.tick()
		command = updater.console.calls[0][0]
		self.assertIn("--hold settings,drivers,emus,picons,bootlogo,spinner", command)
		self.assertIn("--distro openatv --limit 200 --conffiles N", command)

	def test_openatv_overwrite_options_are_respected(self):
		manager = types.SimpleNamespace(**{option: Value(True) for option in plugin.HOLD_OPTIONS.values()}, overwriteConfigFiles=Value("Y"))
		with mock.patch.object(sys.modules["Components.config"].config.plugins, "softwaremanager", manager, create=True):
			self.assertIn("--hold '' --distro openatv --limit 200 --conffiles Y", plugin.runnerOptions())

	def test_interrupted_update_is_reported(self):
		Path(plugin.INSTALLING_FLAG).write_text("1")
		updater = self.make()
		self.assertFalse(Path(plugin.INSTALLING_FLAG).exists())
		Standby.inStandby = None
		updater.tick()
		self.assertEqual(len(POPUPS), 1)
		self.assertIn("interrupted", POPUPS[0][0])

	def test_the_popup_only_says_as_before_when_that_is_true(self):
		updater = self.make()
		Standby.inStandby = None
		for notice, expected in (
				({"status": "error", "code": "upgrade_failed", "args": [255], "changed": True}, "Some packages may have been updated."),
				({"status": "error", "code": "upgrade_failed", "args": [255], "changed": False}, "keeps working as before."),
				({"status": "error", "code": "low_flash", "args": [3]}, "keeps working as before."),
				({"code": "no_restart"}, "Please restart it yourself.")):
			POPUPS.clear()
			plugin.updateState(notice=notice)
			updater.showNotice()
			self.assertTrue(POPUPS[0][0].endswith(expected), (notice, POPUPS[0][0]))

	def test_stale_notice_after_four_weeks(self):
		updater = self.make()
		self.now = SLOT - 86400  # Tuesday, nothing due.
		updater.tick()
		self.assertTrue(plugin.loadState()["enabledSince"])
		self.now += 27 * 86400
		updater.tick()
		self.assertFalse(plugin.loadState().get("notice"))
		self.now += 2 * 86400
		with mock.patch.object(updater, "blockReason", return_value="in_use"):
			updater.tick()
		notice = plugin.loadState()["notice"]
		self.assertEqual(notice["code"], "stale")
		self.assertEqual(plugin.describe(notice), "There has been no successful update for 29 days.")
		plugin.updateState(notice=None)
		self.now += 86400
		with mock.patch.object(updater, "blockReason", return_value="in_use"):
			updater.tick()
		self.assertFalse(plugin.loadState().get("notice"))  # Not every day again.

	def test_success_resets_stale_clock(self):
		updater = self.make()
		self.now = SLOT - 20 * 86400
		updater.tick()  # enabledSince
		self.now = WED_0310
		updater.tick()
		updater.console.answer("uptodate")
		self.assertEqual(plugin.loadState()["lastSuccess"], int(WED_0310))
		self.now += 27 * 86400
		with mock.patch.object(updater, "blockReason", return_value="in_use"):
			updater.tick()
		self.assertFalse(plugin.loadState().get("notice"))


	def test_chosen_days(self):
		plugin.cfg.wed.value = False
		plugin.cfg.tue.value = True
		plugin.cfg.thu.value = True
		self.assertEqual(plugin.selectedDays(), (1, 3))
		updater = self.make()
		updater.tick()  # Wednesday: not chosen.
		self.assertEqual(updater.console.calls, [])
		self.now = datetime(2026, 12, 17, 3, 5).timestamp()  # Thursday.
		updater.tick()
		self.assertEqual(len(updater.console.calls), 1)

	def test_presets_and_no_day(self):
		plugin.cfg.days.value = "weekend"
		self.assertEqual(plugin.selectedDays(), (5, 6))
		plugin.cfg.days.value = "custom"
		plugin.cfg.wed.value = False
		self.assertEqual(plugin.selectedDays(), ())
		self.assertEqual(plugin.nextRunText(), "No day is selected.")

	def test_margin_learns_from_slow_updates(self):
		self.assertEqual(plugin.safetyMargin(), 45 * 60)
		updater = self.make()
		updater.tick()
		self.now += 40 * 60  # This update takes 40 minutes.
		updater.console.answer("updated")
		self.assertEqual(plugin.loadState()["durations"], [40 * 60])
		self.assertEqual(plugin.safetyMargin(), 80 * 60)
		self.session.nextRecording = self.now + 60 * 60
		self.assertEqual(updater.blockReason(), "recording_soon")

	def test_log_is_grouped_newest_first(self):
		Path(plugin.LOG_FILE).write_text(
			"2026-12-14 00:09:30 --- Update run (test mode) ---\n"
			"2026-12-14 00:09:30 Traffic light for vuuno4kse: green\n"
			"2026-12-14 00:09:34 No updates available.\n"
			"2026-12-16 03:00:05 Update due, waiting: The receiver is in use.\n"
			"2026-12-16 03:21:25 --- Update run ---\n"
			"2026-12-16 03:21:29 No updates available.\n")
		lines = plugin.logText().splitlines()
		self.assertTrue(lines[0].startswith(datetime(2026, 12, 16).strftime("%a 16.12.2026  03:21")))
		self.assertTrue(lines[0].endswith("Update run"))
		self.assertEqual(lines[1], "   03:21:29  No updates available.")
		self.assertEqual(lines[3], datetime(2026, 12, 16).strftime("%a 16.12.2026  03:00"))
		self.assertTrue(lines[6].endswith("Test run"))
		self.assertEqual(lines[7], "   00:09:30  Traffic light for vuuno4kse: green")

	def overview(self, log):
		Path(plugin.LOG_FILE).write_text(log)
		colors = {f"\\c00{value:06x}": name for name, value in (("", 0xFFFFFF), ("green:", plugin.GREEN), ("grey:", plugin.GREY), ("yellow:", plugin.YELLOW), ("red:", plugin.RED))}
		text = plugin.overviewText()
		for code, name in colors.items():
			text = text.replace(code, name)
		self.assertNotIn("\\c", text)
		return [" ".join(line.split()) for line in text.split("\n") if line]

	def test_overview_shows_the_update(self):
		day = datetime(2026, 12, 17).strftime("%a")
		self.assertEqual(self.overview(
			"2026-12-17 03:00:21 --- Update run ---\n"
			"2026-12-17 03:00:22 Traffic light for vuuno4kse: green\n"
			"2026-12-17 03:00:28 27 update(s) available:\n"
			"2026-12-17 03:00:28 openatv-version-info 8.0.1-20261215 -> 8.0.1-20261216\n"
			"2026-12-17 03:00:46 Downl Adding system startup for /etc/init.d/dmxcsa.\n"
			"2026-12-17 03:00:46 Upgrade finished, 27 package(s) updated.\n"
			"2026-12-17 03:00:46 The update took 0 min 25 s.\n"
			"2026-12-17 03:00:46 Restarting the receiver after the update.\n"
			"2026-12-17 03:01:35 Started after the update reboot, back to standby.\n"
			"2026-12-17 03:21:11 Started after the update reboot, back to standby.\n"), [
			f"{day} 17.12. 03:00 green:27 packages updated.",
			"openATV 8.0.1, built on 16.12.2026",
			"Duration: 25 s, Restarted: 03:01"])

	def test_overview_joins_quiet_nights(self):
		quiet = "2026-12-{0} 03:00:21 --- Update run ---\n2026-12-{0} 03:00:29 No updates available.\n"
		test = "2026-12-12 20:00:00 --- Update run (test mode) ---\n2026-12-12 20:00:05 3 update(s) available:\n"
		first, last = (datetime(2026, 12, day).strftime("%a %d.%m.") for day in (10, 14))
		self.assertEqual(self.overview(quiet.format(10) + test + quiet.format(13) + quiet.format(14)), [f"{last} 03:00 grey:Up to date since {first}"])
		self.assertTrue(self.overview(quiet.format(10) + test)[0].endswith("yellow:Test run: 3 updates available."))  # Just checked by hand.

	def test_overview_keeps_the_last_word_of_a_night(self):
		red = "2026-12-16 0{0}:00:21 --- Update run ---\n2026-12-16 0{0}:00:22 Traffic light for x: red\n"
		night = red.format(3) + red.format(4)
		self.assertEqual(len(self.overview(night)), 1)
		self.assertTrue(self.overview(night)[0].endswith("yellow:Feed traffic light: red."))
		given_up = self.overview(night + "2026-12-16 06:00:10 No update in the time window (Feed traffic light is red).\n")
		self.assertIn("yellow:No update in the time window.", given_up[0])
		self.assertIn("Feed traffic light: red.", " ".join(given_up))
		self.assertEqual(len([line for line in given_up if "16.12." in line]), 1)

	def test_overview_translates_the_reason(self):
		lines = self.overview("2026-12-16 06:00:10 No update in the time window (The receiver is in use.).\n")
		self.assertIn("The receiver is in use.", " ".join(lines))
		self.assertEqual(plugin.reasonFromText("The receiver is in use."), {"code": "in_use"})

	def test_overview_reads_a_negative_exit_code(self):
		self.assertIn("exit code -9", " ".join(self.overview("2026-12-16 03:00:10 opkg upgrade failed (exit -9).\n")))

	def test_overview_keeps_a_long_installation_together(self):
		lines = self.overview("2026-12-16 03:00:00 --- Update run ---\n"
			"2026-12-16 03:00:10 120 update(s) available:\n"
			"2026-12-16 03:01:00 Installing 120 package(s).\n"
			"2026-12-16 04:30:00 Upgrade finished, 120 package(s) updated.\n")
		self.assertEqual(len(lines), 1)
		self.assertIn("120 packages updated.", lines[0])

	def test_overview_translates_every_reason_the_runner_gives(self):
		for message in ("Feed traffic light is unknown", "Could not read the package list", "Downloading the updates failed"):
			self.assertIn("code", plugin.reasonFromText(message), message)

	def test_overview_shows_errors_red(self):
		for line in ("opkg upgrade failed (exit 124).", "Only 12 MB free in flash, need 30 MB.", "Unexpected error: OSError()", "The last update was interrupted.", "250 updates are more than openATV's limit of 200. openATV"):
			self.assertIn("red:", self.overview(f"2026-12-16 03:00:10 {line}\n")[0])
		self.assertEqual(self.overview("garbage\n"), ["No update run yet."])

	def test_fresh_install_starts_without_a_restart(self):
		PLUGIN_LIST.firstRun = False
		INFOBAR.instance = types.SimpleNamespace(session=Session())
		session = INFOBAR.instance.session
		plugin.cfg.enabled.value = False
		Standby.inStandby = None
		plugin.Plugins()
		self.assertIsNotNone(plugin.updater)
		session.in_exec = False
		plugin.updater.questionTimer.fire()
		self.assertEqual(session.asked, [])  # Waits until the screen of the installer is ready.
		session.in_exec = True
		plugin.updater.questionTimer.fire()
		self.assertFalse(plugin.updater.questionTimer.running)
		callback, text = session.asked.pop()
		self.assertIn("is installed", text)
		callback(False)
		self.assertEqual(session.opened, [])
		callback(True)
		self.assertEqual(session.opened, [(plugin.AutoUpdateSetup, None)])

	def test_update_of_the_plugin_asks_for_a_restart_once(self):
		Standby.inStandby = None
		plugin.updater = self.make()
		PLUGIN_LIST.firstRun = False
		plugin.Plugins()  # Another plugin was installed.
		self.assertFalse(plugin.updater.questionTimer.running)
		with mock.patch.object(plugin, "installedVersion", lambda: "9.9"):
			plugin.Plugins()
			plugin.updater.questionTimer.fire()
			callback, text = self.session.asked.pop()
			self.assertIn("9.9", text)
			callback(True)
			self.assertEqual(self.session.opened, [(TryQuit, 3)])
			plugin.Plugins()
			self.assertFalse(plugin.updater.questionTimer.running)

	def test_installed_version_is_read_from_disk(self):
		self.assertEqual(plugin.installedVersion(), plugin.VERSION)

	def test_removing_the_plugin_forgets_its_settings(self):
		plugin.updater = updater = self.make()
		plugin.cfg.time.value = [4, 30]
		plugin.configfile.reset_mock()
		plugin.autoStart(0)
		plugin.autoStart(1)  # The GUI ends or the plugin was updated: still installed.
		self.assertTrue(plugin.cfg.enabled.value)
		plugin.configfile.save.assert_not_called()
		with mock.patch.object(plugin, "RUNNER", "/nonexistent/runner.py"):
			plugin.autoStart(1)
		self.assertFalse(plugin.cfg.enabled.value)
		self.assertEqual(plugin.cfg.time.value, [3, 0])
		plugin.configfile.save.assert_called_once()
		self.assertFalse(updater.timer.running)
		# Installed again without a GUI restart: starts over and offers the settings.
		PLUGIN_LIST.firstRun = False
		Standby.inStandby = None
		INFOBAR.instance = types.SimpleNamespace(session=Session())
		plugin.Plugins()
		plugin.updater.questionTimer.fire()
		self.assertIn("is installed", INFOBAR.instance.session.asked[0][1])

	def test_removed_plugin_stops_updating(self):
		updater = self.make()
		with mock.patch.object(plugin, "RUNNER", "/nonexistent/runner.py"):
			updater.tick()
		self.assertEqual(updater.console.calls, [])

	def test_icon_follows_skin_resolution(self):
		global DESKTOP_WIDTH
		self.assertEqual(plugin.iconName(), "plugin.png")
		DESKTOP_WIDTH = 1920
		try:
			self.assertEqual(plugin.iconName(), "plugin_fhd.png")
		finally:
			DESKTOP_WIDTH = 1280

	def test_about(self):
		text = plugin.aboutText()
		self.assertIn(f"ATV AutoUpdate {plugin.VERSION}", text)
		self.assertIn("Author: DigitGram", text)
		self.assertIn("License: GPL-2.0-or-later", text)
		self.assertIn("Receiver: Vu+ Uno4K SE", text)
		self.assertIn("Image: OpenATV 7.6.0", text)


class PluginUpdateTest(PluginTest):
	"""The "Update the plugin" entry asks the helper, and nothing else runs meanwhile."""

	def test_the_helper_looks_up_and_then_installs(self):
		updater, answers = self.make(), []
		updater.runPlugin(False, answers.append)
		self.assertTrue(updater.busy)
		command = updater.console.answer("available", code="plugin_available", args=["1.3.0"])
		self.assertIn(f"plugin --current {plugin.VERSION}", command)
		self.assertNotIn("--install", command)
		self.assertFalse(updater.busy)
		updater.runPlugin(True, answers.append)
		self.assertIn("--install", updater.console.answer("updated", code="plugin_updated", args=["1.3.0"]))
		self.assertEqual([answer["code"] for answer in answers], ["plugin_available", "plugin_updated"])

	def test_a_running_update_blocks_it(self):
		updater = self.make()
		mock.patch.object(plugin, "updater", updater).start()
		screen = plugin.AutoUpdateSetup.__new__(plugin.AutoUpdateSetup)
		screen.session = self.session
		updater.busy = True
		screen.moreChosen("plugin")
		self.assertEqual(updater.console.calls, [])

	def test_the_new_version_asks_for_a_restart_even_on_a_closed_screen(self):
		updater = self.make()
		Standby.inStandby = None
		mock.patch.object(plugin, "updater", updater).start()
		screen = plugin.AutoUpdateSetup.__new__(plugin.AutoUpdateSetup)  # Closed: no session, no widgets.
		with mock.patch.object(plugin, "installedVersion", lambda: "9.9"):
			screen.pluginInstalled({"status": "updated", "code": "plugin_updated", "args": ["9.9"]})
			updater.questionTimer.fire()
			self.assertIn("9.9", self.session.asked.pop()[1])
			updater.offerRestart()  # openATV rereads the plugin list later: no second question.
			self.assertFalse(updater.questionTimer.running)

	def test_a_failure_goes_to_the_tv_when_the_screen_is_gone(self):
		mock.patch.object(plugin, "updater", self.make()).start()
		screen = plugin.AutoUpdateSetup.__new__(plugin.AutoUpdateSetup)
		screen.pluginInstalled({"status": "error", "code": "plugin_bad_checksum", "args": [0]})
		self.assertEqual([popup[0] for popup in POPUPS][-1], "The download does not match its checksum, so nothing was installed.")


	def test_the_installation_is_a_job_so_openatv_asks_before_a_shutdown(self):
		updater = self.make()
		updater.runPlugin(False, lambda result: None)
		self.assertEqual(plugin.job_manager.getPendingJobs(), [])  # Looking up changes nothing.
		updater.console.answer("uptodate", code="plugin_latest", args=["1.0"])
		updater.runPlugin(True, lambda result: None)
		self.assertEqual([job.name for job in plugin.job_manager.getPendingJobs()], ["ATV AutoUpdate"])
		updater.console.answer("updated", code="plugin_updated", args=["9.9"])
		self.assertEqual(plugin.job_manager.getPendingJobs(), [])

	def test_the_reason_of_a_failure_reaches_the_debug_log(self):
		updater = self.make()
		updater.runPlugin(True, lambda result: None)
		with mock.patch("builtins.print") as printed:
			updater.console.answer("error", code="plugin_install_failed", args=[255], message="Cannot unpack")
		self.assertIn("Cannot unpack", printed.call_args_list[-1][0][0])
		self.assertFalse(Path(plugin.LOG_FILE).exists())  # The run log would show it as a run of its own.

	def screen(self, updater):
		mock.patch.object(plugin, "updater", updater).start()
		for name in ("selectionChanged", "setFootnote"):
			mock.patch.object(plugin.AutoUpdateSetup, name, lambda *args: None, create=True).start()
		screen = plugin.AutoUpdateSetup.__new__(plugin.AutoUpdateSetup)
		screen.session = self.session
		return screen

	def test_a_new_version_asks_before_it_installs(self):
		updater = self.make()
		screen = self.screen(updater)
		screen.pluginFound({"status": "available", "code": "plugin_available", "args": ["9.9"]})
		callback, text = self.session.asked.pop()
		self.assertIn("9.9", text)
		self.assertEqual(updater.console.calls, [])
		callback(False)
		self.assertEqual(updater.console.calls, [])
		callback(True)
		self.assertIn("--install", updater.console.calls[0][0])

	def test_nothing_is_installed_while_an_update_runs(self):
		updater = self.make()
		screen = self.screen(updater)
		updater.busy = True
		screen.pluginConfirmed(True)
		screen.updateConfirmed(True)
		self.assertEqual(updater.console.calls, [])
		self.assertEqual(len(self.session.opened), 2)  # The notice, twice.

	def test_a_declined_restart_is_offered_again(self):
		updater = self.make()
		Standby.inStandby = None
		screen = self.screen(updater)
		with mock.patch.object(plugin, "installedVersion", lambda: "9.9"):
			updater.offerRestart()
			updater.questionTimer.fire()
			self.session.asked.pop()[0](False)
			screen.pluginFound({"status": "uptodate", "code": "plugin_latest", "args": ["9.9"]})
			updater.questionTimer.fire()
			self.assertIn("9.9", self.session.asked.pop()[1])


class ClosedScreenTest(PluginTest):
	""""Check now" and "Update now" can finish after their screen is gone."""

	def test_the_result_still_reaches_the_tv(self):
		updater = self.make()
		mock.patch.object(plugin, "updater", updater).start()
		screen = plugin.AutoUpdateSetup.__new__(plugin.AutoUpdateSetup)  # Closed: no session, no widgets.
		screen.checkDone({"status": "available", "code": "available", "args": [1], "packages": []})
		self.assertFalse(updater.rebootPending)
		screen.updateDone({"status": "updated", "code": "updated", "args": [1], "packages": []})
		self.assertTrue(updater.rebootPending)
		self.assertEqual([popup[0] for popup in POPUPS], ["1 update available.", "1 package updated."])

	def test_a_failed_upgrade_restarts_as_well(self):
		updater = self.make()
		mock.patch.object(plugin, "updater", updater).start()
		screen = plugin.AutoUpdateSetup.__new__(plugin.AutoUpdateSetup)
		screen.updateDone({"status": "error", "code": "upgrade_failed", "args": [255], "changed": True})
		self.assertTrue(updater.rebootPending)


class MorePageTest(PluginTest):
	def setUp(self):
		super().setUp()
		self.session = Session()

	def more(self, entry):
		screen = plugin.AutoUpdateMore.__new__(plugin.AutoUpdateMore)
		screen.session, closed = self.session, []
		screen.close = lambda *result: closed.append(result)
		with mock.patch.object(plugin.AutoUpdateMore, "__getitem__", lambda _screen, _key: mock.Mock(getCurrent=lambda: ("", entry)), create=True):
			screen.keySelect()
		return closed

	def test_update_now_goes_back_to_the_settings_page(self):
		self.assertEqual(self.more(plugin.cfg.moreUpdate), [("update",)])
		self.assertEqual(self.session.opened, [])

	def test_update_the_plugin_goes_back_to_the_settings_page(self):
		self.assertEqual(self.more(plugin.cfg.morePlugin), [("plugin",)])
		self.assertEqual(self.session.opened, [])

	def test_log_and_about_open_on_top(self):
		self.assertEqual(self.more(plugin.cfg.moreLog) + self.more(plugin.cfg.moreAbout), [])
		self.assertEqual(len(self.session.opened), 2)

	def test_every_entry_has_its_setting(self):
		page = parse(Path(plugin.__file__).parent / "setup.xml").find("setup[@key='ATVAutoUpdateMore']")
		self.assertEqual(len(page), 4)
		for item in page:
			self.assertTrue(hasattr(plugin.cfg, item.text.rsplit(".", 1)[1]), item.text)


class BackupTest(PluginTest):
	"""A backup comes before the install, and without one nothing is installed."""

	def make(self, session=None, drive="/media/hdd", zip="/media/hdd/images/new.zip", commands=("/tmp/imagebackup.sh",)):
		updater = super().make(session)
		plugin.cfg.backup.value = True
		self.addCleanup(setattr, plugin.cfg.backup, "value", False)
		self.screens = []
		self.session.deleteDialog = self.screens.remove
		mock.patch.object(plugin, "findDrive", lambda chosen: drive).start()
		mock.patch.object(plugin, "zips", lambda drive: set()).start()
		mock.patch.object(plugin, "newBackup", lambda drive, before: zip).start()
		mock.patch.object(plugin, "getsize", lambda path: 180 * 1024 * 1024).start()

		def writeScript(session, drive):
			self.screens.append("backup screen")
			return "backup screen", list(commands)
		mock.patch.object(plugin, "writeScript", writeScript).start()
		return updater

	def backupRan(self, updater):
		command, callback, extra = updater.console.calls.pop(0)
		self.assertEqual(command, "/tmp/imagebackup.sh")
		callback("done", 0, extra)

	# Only the tests of this class, not all of PluginTest again.
	def test_backup_comes_before_the_install(self):
		updater = self.make()
		updater.tick()
		self.assertIn("--check", updater.console.answer("available", packages=["a 1 -> 2"]))
		self.backupRan(updater)
		self.assertEqual(self.screens, [])
		command = updater.console.answer("updated", packages=["a 1 -> 2"])
		self.assertNotIn("--check", command)
		self.assertNotIn("--dry-run", command)
		self.assertEqual(self.session.opened, [(TryQuit, 2)])
		self.assertEqual(plugin.loadState()["backups"], ["/media/hdd/images/new.zip"])

	def test_a_drive_that_is_not_plugged_in_stays_chosen(self):
		drive = plugin.DriveSelection(default="auto", choices=[("auto", "Automatic")])
		drive.saved_value = "/media/usb"
		with mock.patch.object(plugin, "drives", lambda: ["/media/hdd"]):
			drive.load()
		self.assertEqual(drive.value, "/media/usb")
		self.assertEqual(drive.choices, ["auto", "/media/hdd", "/media/usb"])

	def test_the_chosen_drive_is_asked_for_and_named_when_missing(self):
		updater = self.make()
		asked = []
		mock.patch.object(plugin, "findDrive", lambda chosen: asked.append(chosen) or "").start()
		plugin.cfg.backupDrive.value = "/media/usb"
		self.addCleanup(setattr, plugin.cfg.backupDrive, "value", "auto")
		updater.tick()
		updater.console.answer("available")
		self.assertEqual(asked, ["/media/usb"])
		self.assertIn("No drive for the backup: /media/usb is missing or full.", Path(plugin.LOG_FILE).read_text())
		self.assertEqual(plugin.loadState()["notice"]["code"], "no_backup_drive")

	def test_no_backup_without_updates(self):
		updater = self.make()
		updater.tick()
		updater.console.answer("uptodate")
		self.assertEqual(updater.console.calls, [])
		self.assertEqual(self.screens, [])
		self.assertEqual(plugin.loadState()["lastSlot"], SLOT)

	def test_a_failed_backup_installs_nothing(self):
		for options, code in (({"drive": ""}, "no_backup_drive"), ({"commands": ()}, "backup_failed"), ({"zip": ""}, "backup_failed")):
			plugin.updateState(lastSlot=0, notice=None, lastSuccess=0)
			updater = self.make(**options)
			updater.tick()
			updater.console.answer("available")
			if "zip" in options:
				self.backupRan(updater)
			self.assertEqual(updater.console.calls, [], options)
			state = plugin.loadState()
			self.assertEqual(state["notice"]["code"], code)
			self.assertEqual(state["lastSlot"], SLOT)
			self.assertFalse(state["lastSuccess"])
			self.assertFalse(updater.busy)
			self.assertEqual(plugin.job_manager.getPendingJobs(), [])

	def test_switched_on_during_the_backup_waits_and_backs_up_once(self):
		updater = self.make()
		updater.tick()
		updater.console.answer("available")
		Standby.inStandby = None
		self.backupRan(updater)
		self.assertEqual(updater.console.calls, [])
		self.assertEqual(updater.lastBlock["code"], "in_use")
		Standby.inStandby = object()
		updater.tick()
		command = updater.console.answer("updated")
		self.assertNotIn("--check", command)

	def backupTakingUntil(self, seconds):
		"""A run whose backup is done `seconds` after the slot. Returns the updater."""
		updater = self.make()
		self.now = SLOT + 600
		updater.tick()
		updater.console.answer("available")
		self.now = SLOT + seconds
		return updater

	def test_a_backup_that_ends_after_the_window_installs_nothing(self):
		for seconds, installs in ((3 * 3600 - 1, True), (3 * 3600, False), (3 * 3600 + 60, False)):
			plugin.updateState(lastSlot=0)
			updater = self.backupTakingUntil(seconds)
			self.backupRan(updater)
			self.assertEqual(len(updater.console.calls), int(installs), seconds)
			self.assertEqual(updater.busy, installs, seconds)
			if installs:
				updater.console.answer("updated")
			else:
				self.assertEqual(plugin.job_manager.getPendingJobs(), [])
				log = Path(plugin.LOG_FILE).read_text()
				self.assertIn("The time window is over or the settings changed during the backup", log)
				updater.tick()  # The window is over: the slot is given up, not run later.
				self.assertEqual(plugin.loadState()["lastSlot"], SLOT)
				self.assertEqual(updater.console.calls, [])
				self.assertIn("No update in the time window (The backup took until the end of the time window.).", Path(plugin.LOG_FILE).read_text())
				self.assertEqual(plugin.describe(plugin.loadState()["lastResult"]), "No update in the time window. The backup took until the end of the time window.")

	def test_switching_the_automatic_updates_off_during_the_backup_stops_before_the_install(self):
		updater = self.backupTakingUntil(1200)
		plugin.cfg.enabled.value = False
		self.backupRan(updater)
		self.assertEqual(updater.console.calls, [])
		self.assertFalse(updater.busy)
		self.assertFalse(plugin.loadState().get("lastSlot"))  # Not marked as done.
		plugin.cfg.enabled.value = True
		updater.tick()
		self.assertNotIn("--check", updater.console.answer("updated"))  # Within the window it goes on, without a second backup.

	def test_switching_on_the_test_mode_during_the_backup_stops_before_the_install(self):
		updater = self.backupTakingUntil(1200)
		plugin.cfg.dryrun.value = True
		self.addCleanup(setattr, plugin.cfg.dryrun, "value", False)
		self.backupRan(updater)
		self.assertEqual(updater.console.calls, [])
		self.assertFalse(updater.busy)
		self.assertEqual(plugin.job_manager.getPendingJobs(), [])

	def test_update_now_backs_up_once(self):
		updater = self.make()
		results = []
		updater.startRun(None, dryRun=False, callback=results.append)
		updater.console.answer("available")
		self.backupRan(updater)
		updater.console.answer("updated")
		self.assertEqual(updater.console.calls, [])
		self.assertEqual([result["status"] for result in results], ["updated"])

	def test_test_runs_make_no_backup(self):
		updater = self.make()
		updater.startRun(None, dryRun=True)
		self.assertIn("--dry-run", updater.console.answer("available"))
		self.assertEqual(updater.console.calls, [])

	def test_overview_shows_one_entry_with_the_backup(self):
		Path(plugin.LOG_FILE).write_text(
			"2026-12-16 03:00:00 --- Update run ---\n"
			"2026-12-16 03:00:05 2 update(s) available:\n"
			"2026-12-16 03:00:06 Creating a backup on /media/hdd before the update.\n"
			"2026-12-16 03:20:00 Backup finished: x.zip (180 MB, 19 min 54 s)\n"
			"2026-12-16 03:20:01 --- Update run ---\n"
			"2026-12-16 03:20:40 Upgrade finished, 2 package(s) updated.\n")
		text = plugin.overviewText()
		self.assertIn("2 packages updated.", text)
		self.assertIn("Backup saved before the update.", text)
		self.assertNotIn("available", text)


class SelfCheckTest(PluginTest):
	"""After an update the box is compared with what worked before."""

	def test_a_snapshot_is_kept_only_when_something_was_installed(self):
		for status, kept in (("uptodate", False), ("retry", False), ("updated", True)):
			plugin.updateState(lastSlot=0, selfcheck=None)
			updater = self.make()
			updater.tick()
			self.assertTrue(plugin.loadState()["selfcheck"])  # Taken before the install.
			updater.console.answer(status)
			self.assertEqual(bool(plugin.loadState()["selfcheck"]), kept, status)

	def test_checked_a_while_after_the_start(self):
		plugin.updateState(selfcheck={"time": self.now}, lastSlot=SLOT)
		updater = self.make()
		found = [["service", "oscam"], ["plugin", "Extensions/Foo"]]
		with mock.patch.object(plugin, "compare", lambda before, errors, folder: found):
			updater.tick()
			self.assertTrue(plugin.loadState()["selfcheck"])  # Too early, services still start.
			self.now += plugin.SELFCHECK_DELAY
			updater.tick()
		self.assertIsNone(plugin.loadState()["selfcheck"])
		notice = plugin.loadState()["notice"]
		self.assertEqual(plugin.describe(notice), "oscam is no longer running.\nPlugin Extensions/Foo no longer loads.")
		Standby.inStandby = None
		updater.showNotice()
		self.assertIn("Something has changed", POPUPS[0][0])

	def test_all_fine_shows_nothing(self):
		plugin.updateState(selfcheck={"time": self.now}, lastSlot=SLOT, notice=None)
		updater = self.make()
		self.now += plugin.SELFCHECK_DELAY
		with mock.patch.object(plugin, "compare", lambda before, errors, folder: []):
			updater.tick()
		self.assertIsNone(plugin.loadState().get("notice"))
		self.assertIn("Self-check after the update: all fine.", Path(plugin.LOG_FILE).read_text())

	def test_deep_standby_waits_for_the_check(self):
		plugin.updateState(selfcheck={"time": self.now})
		updater = self.make()
		updater.wokeForUpdate = True
		updater.backToDeepStandby()
		self.assertEqual(self.session.opened, [])

	def test_overview_shows_the_check_also_days_later(self):
		update = ("2026-12-16 03:00:00 --- Update run ---\n"
			"2026-12-16 03:00:40 Upgrade finished, 2 package(s) updated.\n")
		Path(plugin.LOG_FILE).write_text(update
			+ "2026-12-19 18:05:00 Self-check problem (mount): /media/usb\n"
			+ "2026-12-19 18:05:00 Self-check after the update: 1 problem(s).\n")
		text = plugin.overviewText()
		self.assertIn("2 packages updated.", text)
		self.assertIn("Self-check: /media/usb is no longer mounted.", text)
		self.assertNotIn("19.12.", text)
		Path(plugin.LOG_FILE).write_text(update + "2026-12-16 03:06:00 Self-check after the update: all fine.\n")
		self.assertIn("Self-check: all fine.", plugin.overviewText())


# unittest would run every inherited test a second time.
for name in [name for name in vars(PluginTest) if name.startswith("test_")]:
	setattr(BackupTest, name, None)
	setattr(SelfCheckTest, name, None)
	setattr(ClosedScreenTest, name, None)
	setattr(MorePageTest, name, None)
	setattr(PluginUpdateTest, name, None)


class RealLogTest(RunnerBase):
	"""Feeds what runner.py really writes into the overview, so the two cannot drift apart."""

	def result(self, *args, **env):
		(self.dir / "log").unlink(missing_ok=True)
		self.run_runner("run", "--box", "x", *args, **env)
		with mock.patch.object(plugin, "LOG_FILE", str(self.dir / "log")):
			return plugin.overview(plugin.readLog())[0]

	def test_every_result_of_the_runner_is_recognized(self):
		self.assertEqual((self.result()["code"], self.result()["args"]), ("updated", [2]))
		self.assertEqual(self.result("--dry-run")["code"], "available")
		self.assertEqual(self.result("--limit", "1")["args"], [2, 1])
		self.assertEqual(self.result(FAKE_UPGRADE_RC="3")["args"], [3])
		self.assertEqual(self.result(FAKE_DOWNLOAD_RC="1")["code"], "download_failed")
		self.assertEqual(self.result(FAKE_UPDATE_RC="1")["code"], "list_failed")
		self.assertEqual(self.result(ATVAU_MIN_FREE_MB="999999999")["code"], "low_flash")
		self.assertEqual(self.result(ATVAU_MIN_FREE_MB="1", ATVAU_INSTALLING="/nonexistent/flag")["code"], "unexpected")
		(self.dir / "upgradable").write_text("")
		self.assertEqual(self.result()["code"], "uptodate")
		self.setLight("rot.png")
		self.assertEqual(self.result()["args"], ["red"])


if __name__ == "__main__":
	unittest.main()
