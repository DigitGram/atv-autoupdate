from datetime import datetime
from json import dump, load, loads
from os import fsync, remove, replace
from os.path import basename, dirname, exists, getmtime, getsize, join
from shlex import quote
from sys import maxsize
from textwrap import wrap
from types import SimpleNamespace
from time import localtime, monotonic, strftime, time

from enigma import eActionMap, eStreamServer, eTimer, getDesktop

import Screens.Standby
import Tools.Notifications
from Components.ActionMap import ActionMap
from Components.config import ConfigClock, ConfigSelection, ConfigSubsection, ConfigYesNo, config, configfile
from Components.Console import Console
from Components.PluginComponent import plugins
from Components.ScrollLabel import ScrollLabel
from Components.Sources.StaticText import StaticText
from Components.SystemInfo import BoxInfo
from Components.Task import Job, job_manager
from Plugins.Plugin import PluginDescriptor
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.Setup import Setup
from Screens.Standby import QUIT_REBOOT, QUIT_RESTART, QUIT_SHUTDOWN, Standby, TryQuitMainloop

from . import N_, PluginLanguageDomain, _, ngettext
from .backup import drives, findDrive, newBackup, prune, writeScript, zips
from .history import overview, runs
from .schedule import DAY_PRESETS, current_slot, next_slot
from .selfcheck import compare, snapshot

VERSION = "1.2.1"
AUTHOR = "DigitGram"
RUNNER = join(dirname(__file__), "runner.py")
STATE_FILE = "/etc/enigma2/atv-autoupdate.state"
REBOOT_FLAG = "/etc/enigma2/atv-autoupdate.reboot"
LOG_FILE = "/etc/enigma2/atv-autoupdate.log"
INSTALLING_FLAG = "/etc/enigma2/atv-autoupdate.installing"  # Written by runner.py while opkg upgrades.
DEEP_FLAG = "/etc/enigma2/.deep"  # Written by enigma2.sh after a start from deep standby, removed by Navigation.

TICK_MS = 60 * 1000  # Check the schedule once a minute.
RETRY_SECONDS = 30 * 60  # Traffic light not green or feed unreachable: ask again later.
RECORDING_MARGIN = 45 * 60  # No update when a recording or zap timer starts within this time ...
KEEP_DURATIONS = 5  # ... or within twice the longest of the last real updates (slow lines).
ENFORCE_SECONDS = 180  # After our own reboot or wakeup, keep the box in standby this long.
WAKE_IDLE_SECONDS = 20 * 60  # Woken from deep standby but nothing due soon: switch off again.
CLOCK_WAIT_SECONDS = 30 * 60  # Woken from deep standby, but the clock stays unset this long: switch off again.
NIGHT_FLAG_SECONDS = 3 * 3600  # An older "installing" flag is a power cut, not a restart that is still going on.
STALE_SECONDS = 28 * 86400  # No successful run for this long: tell whoever switches the box on.
CLOCK_VALID = 1704067200  # 2024. An earlier time means the box has not set its clock yet.
FP_WAKEUP = "/proc/stb/fp/was_timer_wakeup"
SELFCHECK_DELAY = 5 * 60  # After a start, give services and plugins this long before we look.
SHUTDOWN_TIMERS = (4, 6, 7, 8)  # openATV's power timers: auto deep standby, deep standby, reboot, restart.
SUCCESS = ("uptodate", "updated", "available")

class DriveSelection(ConfigSelection):
	"""The drive for the backups. openATV drops a saved choice it does not know, so a drive that is not
	plugged in right now has to stay one of the choices."""

	def load(self):
		if self.saved_value:
			self.offer(self.saved_value)
		ConfigSelection.load(self)

	def offer(self, keep):
		"""The drives mounted now are the choices, plus `keep`."""
		mounted = drives()
		choices = [("auto", _("Automatic"))] + [(path, path) for path in mounted]
		if keep != "auto" and keep not in mounted:
			choices.append((keep, _("%s (not connected)") % keep))
		self.setChoices(choices, default="auto")


config.plugins.atvautoupdate = ConfigSubsection()
cfg = config.plugins.atvautoupdate
cfg.enabled = ConfigYesNo(default=False)
cfg.days = ConfigSelection(default="daily", choices=[
	("daily", _("Every day")),
	("weekdays", _("Monday to Friday")),
	("weekend", _("Saturday and Sunday")),
	("custom", _("Choose days")),
])
DAY_KEYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
for dayKey in DAY_KEYS:  # One tick box per weekday, used with "Choose days". Pre-ticked: Wednesday.
	setattr(cfg, dayKey, ConfigYesNo(default=dayKey == "wed"))
cfg.time = ConfigClock(default=int(datetime(2000, 1, 1, 3, 0).timestamp()))
cfg.window = ConfigSelection(default="3", choices=[(str(hours), ngettext("%d hour", "%d hours", hours) % hours) for hours in (1, 2, 3, 4, 6)])
cfg.reboot = ConfigYesNo(default=True)
cfg.wakeup = ConfigYesNo(default=False)
cfg.notice = ConfigYesNo(default=True)
cfg.dryrun = ConfigYesNo(default=False)
cfg.backup = ConfigYesNo(default=False)
cfg.backupDrive = DriveSelection(default="auto", choices=[("auto", _("Automatic"))])
cfg.backups = ConfigSelection(default="3", choices=[str(number) for number in range(1, 6)])
for menuKey in ("moreLog", "moreUpdate", "morePlugin", "moreAbout"):  # Entries of the "More" page, which have no value.
	setattr(cfg, menuKey, ConfigSelection(default="go", choices=[("go", " ")]))

updater = None

REASONS = {
	"in_use": N_("The receiver is in use."),
	"shutdown": N_("The receiver is shutting down."),
	"recording": N_("A recording is running."),
	"recording_soon": N_("A recording starts soon."),
	"zap_soon": N_("A timer switches channels soon."),
	"streaming": N_("Someone is streaming from the receiver."),
	"jobs": N_("Background jobs are running."),
	"updating": N_("An update is still running."),
	"shutdown_timer": N_("A shutdown or restart timer is due soon."),
	"window_over": N_("The backup took until the end of the time window."),
}
PLUGIN_TEXTS = {
	"plugin_latest": N_("ATV AutoUpdate %s is the newest version."),
	"plugin_available": N_("Version %s is available."),
	"plugin_check_failed": N_("Could not check for a new version. Is the receiver online?"),
	"plugin_download_failed": N_("The new version could not be downloaded."),
	"plugin_bad_checksum": N_("The download does not match its checksum, so nothing was installed."),
	"plugin_install_failed": N_("Installing the new version failed (opkg exit code %d)."),
}
LIGHTS = {"green": N_("green"), "yellow": N_("yellow"), "red": N_("red")}
PROBLEMS = {
	"service": N_("%s is no longer running."),
	"mount": N_("%s is no longer mounted."),
	"network": N_("The network connection is gone."),
	"package": N_("Package %s is only half installed."),
	"plugin": N_("Plugin %s no longer loads."),
	"crash": N_("There is a new crash log: %s"),
}


def log(text):
	print(f"[ATVAutoUpdate] {text}")
	try:
		with open(LOG_FILE, "a") as fd:
			fd.write(f"{strftime('%Y-%m-%d %H:%M:%S')} {text}\n")
	except OSError:
		pass


def loadState():
	try:
		with open(STATE_FILE) as fd:
			return load(fd)
	except (OSError, ValueError):
		return {}


def updateState(**values):
	state = loadState()
	state.update(values)
	try:
		with open(STATE_FILE + ".tmp", "w") as fd:
			dump(state, fd)
			fd.flush()
			fsync(fd.fileno())  # On flash file systems the rename alone is not enough.
		replace(STATE_FILE + ".tmp", STATE_FILE)  # A power cut never leaves a half-written file.
	except OSError as err:
		log(f"Cannot write {STATE_FILE}: {err}")


def removeFile(path):
	try:
		remove(path)
	except OSError:
		pass


def parseResult(data):
	for line in reversed((data or "").splitlines()):
		if line.startswith("RESULT "):
			try:
				return loads(line[7:])
			except ValueError:
				break
	return {"status": "error", "code": "no_answer", "message": "The update helper gave no answer", "packages": []}


def needsRestart(result):
	"""A failed upgrade may still have replaced files, so the receiver restarts then as well."""
	return result["status"] == "updated" or (result.get("code") == "upgrade_failed" and result.get("changed", True))


def describeProblem(kind, name):
	"""One finding of the self-check, translated."""
	text = _(PROBLEMS[kind])
	return text % name if "%s" in text else text


def pluginErrors():
	return [warning[0] for warning in getattr(plugins, "warnings", [])]


def crashFolder():
	return getattr(getattr(getattr(config, "crash", None), "debug_path", None), "value", "/home/root/logs/")


def describe(result):
	"""Translated text for a result from runner.py or the plugin itself."""
	code = result.get("code")
	args = result.get("args") or [0]
	if code in REASONS:
		text = _(REASONS[code])
	elif code == "light":
		text = _("Feed traffic light: %s.") % _(LIGHTS[args[0]]) if args[0] in LIGHTS else _("The feed traffic light could not be read.")
	elif code in PLUGIN_TEXTS:
		text = _(PLUGIN_TEXTS[code])
		text = text % args[0] if "%" in text else text
	elif code == "list_failed":
		text = _("The package list could not be read.")
	elif code == "download_failed":
		text = _("The updates could not be downloaded.")
	elif code == "uptodate":
		text = _("No updates available.")
	elif code == "available":
		text = ngettext("%d update available.", "%d updates available.", args[0]) % args[0]
	elif code == "updated":
		text = ngettext("%d package updated.", "%d packages updated.", args[0]) % args[0]
	elif code == "low_flash":
		text = _("Not enough free flash memory (%d MB).") % args[0]
	elif code == "selfcheck":
		text = "\n".join(describeProblem(*problem) for problem in args)
	elif code == "no_backup_drive":
		text = _("The backup drive is missing or full, so nothing was installed.")
	elif code == "backup_failed":
		text = _("The backup failed, so nothing was installed.")
	elif code == "upgrade_failed":
		text = _("Installing the updates failed (opkg exit code %d).") % args[0]
	elif code == "unexpected":
		text = _("Unexpected error: %s") % args[0]
	elif code == "no_answer":
		text = _("The update helper gave no answer.")
	elif code == "too_many":
		text = _("%(count)d updates are waiting, more than openATV's limit of %(limit)d. openATV recommends an online flash in this case.") % {"count": args[0], "limit": args[1] if len(args) > 1 else 0}
	elif code == "hold_failed":
		text = _("Some packages could not be held back (opkg exit code %d), so nothing was installed.") % args[0]
	elif code == "no_restart":
		text = _("The receiver was not restarted after the update. Please restart it yourself.")
	elif code == "interrupted":
		text = _("The last update was interrupted, for example by a power cut.")
	elif code == "stale":
		text = _("There has been no successful update for %d days.") % args[0]
	elif code == "skipped":
		text = f"{_('No update in the time window.')} {describe(result.get('reason') or {})}".strip()
	else:
		text = result.get("message", "")
	return text


def formatTime(timestamp):
	return strftime("%a %d.%m. %H:%M", localtime(timestamp))


def selectedDays():
	if cfg.days.value == "custom":
		return tuple(number for number, key in enumerate(DAY_KEYS) if getattr(cfg, key).value)
	return DAY_PRESETS[cfg.days.value]


def safetyMargin():
	durations = loadState().get("durations", [])
	return max(RECORDING_MARGIN, 2 * max(durations, default=0))


def iconName():
	"""Full HD and larger skins stretch the 100x40 icon, so they get a sharp 150x60 one."""
	try:
		return "plugin_fhd.png" if getDesktop(0).size().width() > 1280 else "plugin.png"
	except Exception:
		return "plugin.png"


def aboutText():
	receiver = f"{BoxInfo.getItem('displaybrand') or ''} {BoxInfo.getItem('displaymodel') or boxName()}".strip()
	image = f"{BoxInfo.getItem('displaydistro') or 'openATV'} {BoxInfo.getItem('imageversion') or ''}".strip()
	return "\n".join([
		f"ATV AutoUpdate {VERSION}",
		_("Author: %s") % AUTHOR,
		_("License: %s") % "GPL-2.0-or-later",
		"",
		_("Installs openATV online updates automatically on a schedule, only in standby and only when the feed traffic light is green."),
		_("It stays within the installed openATV version. To move to a new version, for example from 7.6 to 8.0, you still have to flash it yourself."),
		"",
		_("Receiver: %s") % receiver,
		_("Image: %s") % image,
	])


def boxName():
	return BoxInfo.getItem("BoxName") or BoxInfo.getItem("model") or "unknown"


HOLD_OPTIONS = {
	"settings": "overwriteSettingsFiles",
	"drivers": "overwriteDriversFiles",
	"emus": "overwriteEmusFiles",
	"picons": "overwritePiconsFiles",
	"bootlogo": "overwriteBootlogoFiles",
	"spinner": "overwriteSpinnerFiles",
}


def runnerOptions():
	"""openATV's own update rules, read from its software manager settings."""
	manager = getattr(config.plugins, "softwaremanager", None)
	hold = [category for category, option in HOLD_OPTIONS.items() if not getattr(getattr(manager, option, None), "value", False)]
	conffiles = "Y" if getattr(getattr(manager, "overwriteConfigFiles", None), "value", "N") == "Y" else "N"
	limit = int(BoxInfo.getItem("UpdateLimit", 200) or 200)
	distro = BoxInfo.getItem("distro") or "openatv"
	return f"--hold {quote(','.join(hold))} --distro {quote(distro)} --limit {limit} --conffiles {conffiles}"


def skipCec(skip):
	"""Makes openATV leave out its next HDMI-CEC on or off message to the TV and the AV receiver."""
	try:
		from Components.HdmiCec import hdmi_cec
		hdmi_cec.instance.tv_skip_messages = skip
	except Exception as err:  # No HDMI-CEC on this box, so nothing can wake the TV either.
		print(f"[ATVAutoUpdate] HDMI-CEC not available: {err}")


receiverWakeup = None  # The user's setting while we hold it back.


def holdReceiver(hold):
	"""openATV 8.0 also wakes the AV receiver for volume forwarding, apart from the message skipCec() drops.
	Changed only in memory, and put back as soon as the box is in standby."""
	global receiverWakeup
	try:
		setting = config.hdmicec.control_receiver_wakeup
	except AttributeError:  # No HDMI-CEC on this box.
		return
	if hold and receiverWakeup is None:
		receiverWakeup, setting.value = setting.value, False
	elif not hold and receiverWakeup is not None:
		setting.value, receiverWakeup = receiverWakeup, None


def timerWakeup():
	"""Whether a timer woke the box, as the front panel reports it. None when the box cannot tell."""
	if getattr(getattr(getattr(config, "workaround", None), "deeprecord", None), "value", False):
		return None  # openATV's setting for boxes whose driver does not report it.
	try:
		from Tools import StbHardware
		known = StbHardware.wasTimerWakeup  # Set once openATV has read it, which clears it on the hardware.
		if known is not None:
			return bool(known)
		with open(FP_WAKEUP) as fd:  # Read it ourselves, so that openATV still finds it.
			return int(fd.read().strip()) != 0
	except (AttributeError, ImportError, OSError, ValueError):
		return None


def isOurWakeup(wakeupType, timerTime):
	planned = loadState().get("plannedWakeup", 0)
	if not (cfg.enabled.value and cfg.wakeup.value and planned > 0 and wakeupType == 3 and abs(timerTime - planned) < 600):
		return False
	byTimer = timerWakeup()
	if byTimer is False:
		return False  # Switched on by hand, even if that was close to the start time.
	if time() < CLOCK_VALID:
		return byTimer is True
	return -1800 < time() - planned < 600


def upgradeStillRunning():
	"""opkg goes on when Enigma2 restarts or crashes during an update."""
	try:
		with open(INSTALLING_FLAG) as fd:
			pid = int(fd.read())
		with open(f"/proc/{pid}/cmdline", "rb") as fd:
			return b"runner.py" in fd.read()
	except (OSError, ValueError):
		return False


def silenceDeepStandby():
	"""Keeps openATV from switching the TV and the AV receiver off when we go back to deep standby:
	someone may watch another input. The setting is not saved, so it holds until Enigma2 ends."""
	try:
		config.hdmicec.handle_deepstandby_events.value = False
	except AttributeError:  # No HDMI-CEC on this box.
		pass


def interruptedAtNight():
	"""Enigma2 ended while an update without anyone watching was installing, for example in a crash.
	The flag is written by runner.py, the state by install()."""
	try:
		recent = time() < CLOCK_VALID or time() - getmtime(INSTALLING_FLAG) < NIGHT_FLAG_SECONDS
	except OSError:
		return False
	return recent and bool(loadState().get("unattended"))


def startedByUs():
	"""For the time before Navigation exists, which is when openATV switches the TV on."""
	if exists(REBOOT_FLAG) or interruptedAtNight():
		return True
	try:
		wakeup = [int(number) for number in config.misc.nextWakeup.value.split(",")]
		return exists(DEEP_FLAG) and isOurWakeup(wakeup[3], wakeup[2])
	except (AttributeError, IndexError, ValueError):
		return False


class UpdateJob(Job):
	"""Listed among openATV's background jobs during a run, so that openATV asks before someone switches
	the box off or reboots it. It only mirrors the run and cannot be cancelled."""
	progress = 0

	def __init__(self):
		Job.__init__(self, "ATV AutoUpdate")
		self.tasks = [SimpleNamespace(name=_("Update run"))]  # openATV's job view shows this name.

	def start(self, callback):
		self.callback = callback
		self.status = self.IN_PROGRESS

	def cancel(self):
		pass

	def done(self):
		if self.callback:
			callback, self.callback = self.callback, None
			callback(self, None, [])
		elif self in job_manager.active_jobs:  # Still waiting behind another job.
			job_manager.active_jobs.remove(self)


class AutoUpdater:
	def __init__(self, session):
		self.session = session
		self.console = Console()
		self.busy = False
		self.runStarted = 0
		self.job = None
		self.backupScreen = None
		self.backupSlot = None  # The night that already has its backup.
		self.tookSnapshot = False
		self.checkAt = monotonic() + SELFCHECK_DELAY if loadState().get("selfcheck") else 0
		self.openSlot = None
		self.nextTry = 0
		self.lastBlock = {}
		self.rebootPending = False
		self.resumed = False  # An update from before a GUI restart is still running.
		self.clockGiveUp = monotonic() + CLOCK_WAIT_SECONDS
		self.wokeForUpdate = False
		self.enforcing = False
		self.keyPressed = False
		self.enforceUntil = 0
		self.enforceTimer = eTimer()
		self.enforceTimer.callback.append(self.enforceStandby)
		self.offeredVersion = VERSION
		self.question = None
		self.questionTimer = eTimer()
		self.questionTimer.callback.append(self.askQuestion)
		self.timer = eTimer()
		self.timer.callback.append(self.tick)
		self.bootCheck()
		self.timer.start(TICK_MS, False)

	# --- Boot: return to standby after our own reboot or wakeup ---

	def bootCheck(self):
		night = interruptedAtNight()  # Before the flag is removed.
		if upgradeStillRunning():
			log("An update from before the GUI restart is still running.")
			self.resumed = night
		elif exists(INSTALLING_FLAG):
			removeFile(INSTALLING_FLAG)
			log("The last update was interrupted.")
			if cfg.notice.value:
				updateState(notice={"code": "interrupted", "message": "The last update was interrupted"})
		if exists(REBOOT_FLAG):
			removeFile(REBOOT_FLAG)
			log("Started after the update reboot, back to standby.")
			self.startEnforcing()
		elif self.wokeByUs():
			log("Woken from deep standby for the update.")
			self.wokeForUpdate = True
			self.startEnforcing()
		elif night:
			log("Started while an update was running at night, back to standby.")
			self.startEnforcing()
		if not self.enforcing:
			skipCec(False)  # Plugins() held these back before Navigation existed, because it guessed this start was ours.
			holdReceiver(False)

	def wokeByUs(self):
		try:
			return isOurWakeup(self.session.nav.wakeuptyp, self.session.nav.timertime)
		except AttributeError:
			return False

	def startEnforcing(self):
		self.enforcing = True
		self.keyPressed = False
		self.session.nav.skipWakeup = True  # Stops Navigation from leaving standby after its time sync.
		eActionMap.getInstance().bindAction("", -maxsize - 1, self.keyListener)
		self.enforceUntil = monotonic() + ENFORCE_SECONDS  # The wall clock may jump right after boot.
		self.enforceTimer.start(1000, False)

	def keyListener(self, key, flag):
		if flag == 0:  # Any key on the remote or the front panel.
			self.keyPressed = True
		return 0

	def enforceStandby(self):
		if self.keyPressed or monotonic() > self.enforceUntil:
			self.enforcing = False
			self.enforceTimer.stop()
			skipCec(False)
			holdReceiver(False)
			eActionMap.getInstance().unbindAction("", self.keyListener)
			if self.keyPressed and self.wokeForUpdate:
				log("Someone switched the receiver on, it stays on.")
				self.wokeForUpdate = False
			return
		if Screens.Standby.inStandby:
			holdReceiver(False)
		dialog = self.session.current_dialog
		if not Screens.Standby.inStandby and not Screens.Standby.inTryQuitMainloop and self.session.in_exec and dialog and dialog.ALLOW_SUSPEND:
			skipCec(True)  # The TV was left alone, so do not switch it off either: someone may watch another input.
			self.session.open(Standby)

	def stop(self):
		for timer in (self.timer, self.enforceTimer, self.questionTimer):
			timer.stop()

	# --- After an installation ---

	def offerSetup(self):
		if not cfg.enabled.value:
			self.ask(_("ATV AutoUpdate is installed.\n\nAutomatic updates stay off until you switch them on. Open the settings now?"), self.openSettings)

	def offerRestart(self, again=False):
		"""After an update of the plugin, whether through openATV's plugin list or our own "Update the plugin"."""
		version = installedVersion()
		if again or version != self.offeredVersion:
			self.offeredVersion = version  # Ask once per version, not after every change of the plugin list.
			self.ask(_("ATV AutoUpdate was updated to version %s.\n\nThe new version takes effect after a GUI restart. Restart the GUI now?") % version, self.restartGui)

	def ask(self, text, callback):
		self.question = (text, callback)
		self.questionTimer.start(1000, False)

	def askQuestion(self):
		if self.session.in_exec and not Screens.Standby.inStandby and not Screens.Standby.inTryQuitMainloop:
			self.questionTimer.stop()
			text, callback = self.question
			self.session.openWithCallback(callback, MessageBox, text, MessageBox.TYPE_YESNO)

	def openSettings(self, answer):
		if answer:
			self.session.open(AutoUpdateSetup)

	def restartGui(self, answer):
		if answer:
			self.session.open(TryQuitMainloop, retvalue=QUIT_RESTART)

	# --- Schedule ---

	def tick(self):
		if self.busy or not exists(RUNNER):  # Removed over SSH, but still in memory until the next GUI restart.
			return
		self.showNotice()
		if self.checkAt and monotonic() >= self.checkAt and not upgradeStillRunning():
			self.selfCheck()
		if self.wokeForUpdate and not self.enforcing and not Screens.Standby.inStandby and not Screens.Standby.inTryQuitMainloop:
			self.wokeForUpdate = False  # Switched on later: the next standby is theirs, not ours.
			log("Someone switched the receiver on, it stays on.")
		if self.resumed and not upgradeStillRunning():
			self.resumed = False  # Nobody saw the result of this one, so the receiver restarts as after any update.
			log("The update from before the GUI restart is finished.")
			if cfg.reboot.value:
				self.rebootPending = True
		if self.rebootPending:
			self.tryReboot()
			return
		now = time()
		self.checkStale(now)
		if now < CLOCK_VALID:  # The slots would be counted from 1970.
			if self.wokeForUpdate and not self.enforcing and monotonic() > self.clockGiveUp:
				self.backToDeepStandby()
			return
		if not cfg.enabled.value:
			return
		hour, minute = cfg.time.value
		slot = current_slot(now, selectedDays(), hour, minute, int(cfg.window.value) * 3600)
		if self.openSlot and slot != self.openSlot:
			self.giveUp(self.openSlot)
		if slot is None or slot <= loadState().get("lastSlot", 0):
			if self.wokeForUpdate and not self.enforcing:
				upcoming = next_slot(now, selectedDays(), hour, minute)
				if upcoming is None or upcoming - now > WAKE_IDLE_SECONDS:
					self.backToDeepStandby()
			return
		self.openSlot = slot
		if now < self.nextTry:
			return
		reason = self.blockReason()
		if reason:
			self.setBlock(reason, "Update due, waiting")
			return
		self.startRun(slot)

	def setBlock(self, reason, prefix):
		if reason != self.lastBlock.get("code"):
			names = f" ({', '.join(job.name for job in job_manager.getPendingJobs())})" if reason == "jobs" else ""
			log(f"{prefix}: {REASONS[reason]}{names}")
		self.lastBlock = {"code": reason, "message": REASONS[reason]}

	def checkStale(self, now):
		if now < CLOCK_VALID:
			return  # Otherwise the clock setting later looks like years without an update.
		state = loadState()
		if not cfg.enabled.value:
			if state.get("enabledSince"):
				updateState(enabledSince=0)
			return
		if not state.get("enabledSince"):
			updateState(enabledSince=int(now))
			return
		since = max(state.get("lastSuccess", 0), state["enabledSince"])
		if now - max(since, state.get("staleNotice", 0)) > STALE_SECONDS:
			days = int((now - since) // 86400)
			log(f"No successful update for {days} days.")
			updateState(staleNotice=int(now))
			if cfg.notice.value:
				updateState(notice={"code": "stale", "args": [days], "message": f"No successful update for {days} days"})

	def blockReason(self):
		if not Screens.Standby.inStandby:
			return "in_use"
		if Screens.Standby.inTryQuitMainloop:
			return "shutdown"
		if upgradeStillRunning():
			return "updating"
		nav = self.session.nav
		if nav.getRecordings():
			return "recording"
		nextRecording = nav.RecordTimer.getNextRecordingTime()
		if isinstance(nextRecording, tuple):
			nextRecording = nextRecording[0]
		margin = safetyMargin()
		if 0 < nextRecording - time() < margin:
			return "recording_soon"
		nextZap = getattr(nav.RecordTimer, "getNextZapTime", lambda: -1)()
		if 0 < nextZap - time() < margin:
			return "zap_soon"
		clients = [client for client in eStreamServer.getInstance().getConnectedClients() if not (len(client) == 3 and client[0] == "::ffff:127.0.0.1")]
		if clients:
			return "streaming"
		if job_manager.getPendingJobs():
			return "jobs"
		# These switch the box off or restart it even while opkg is installing.
		scheduler = getattr(nav, "Scheduler", None) or getattr(nav, "PowerTimer", None)  # The older name on openATV 7.6.
		now = time()
		for timer in getattr(scheduler, "timer_list", []):
			if timer.disabled or timer.timerType not in SHUTDOWN_TIMERS:
				continue
			if 0 < timer.begin - now < margin or timer.begin <= now < timer.end:
				return "shutdown_timer"
		return ""

	def giveUp(self, slot):
		message = f"No update in the time window ({self.lastBlock.get('message', 'unknown reason')})."
		log(message)
		self.finishSlot(slot, {"status": "skipped", "code": "skipped", "reason": self.lastBlock, "message": message, "packages": []})

	def finishSlot(self, slot, result):
		self.openSlot = None
		self.nextTry = 0
		self.lastBlock = {}
		updateState(lastSlot=slot, lastRun=int(time()), lastResult=result)
		if result["status"] == "error" and cfg.notice.value:
			updateState(notice=result)  # Shown the next time someone switches the receiver on.

	def showNotice(self):
		if Screens.Standby.inStandby or Screens.Standby.inTryQuitMainloop or not self.session.in_exec:
			return
		notice = loadState().get("notice")
		if notice:
			updateState(notice=None)
			details = describe(notice) if isinstance(notice, dict) else str(notice)
			code = notice.get("code") if isinstance(notice, dict) else None
			if code == "selfcheck":
				text = _("Something has changed since the automatic update:\n%s") % details
			elif code == "no_restart":
				text = details  # The update itself worked.
			elif code == "interrupted" or (code == "upgrade_failed" and needsRestart(notice)):
				text = _("The automatic update did not work:\n%s\n\nSome packages may have been updated.") % details
			else:
				text = _("The automatic update did not work:\n%s\n\nThe receiver keeps working as before.") % details
			Tools.Notifications.AddPopup(text, MessageBox.TYPE_WARNING, -1, "ATVAutoUpdate")

	# --- Running the helper ---

	def startRun(self, slot, dryRun=None, callback=None):
		self.busy = True
		self.runStarted = time()
		self.tookSnapshot = False
		dryRun = cfg.dryrun.value if dryRun is None else dryRun
		if not dryRun:
			self.addJob()
			if cfg.backup.value and (slot is None or slot != self.backupSlot):
				self.runHelper("--check", self.checkedForBackup, (slot, callback))
				return
			self.install(slot, callback)
			return
		self.runHelper("--dry-run", self.runFinished, (slot, dryRun, callback))

	def install(self, slot, callback):
		self.tookSnapshot = not loadState().get("selfcheck")  # An older one that was not compared yet stays.
		updateState(unattended=slot is not None)  # Read after a crash: a manual run needs no standby.
		if self.tookSnapshot:
			updateState(selfcheck=snapshot(pluginErrors(), int(time())))
		self.runHelper("", self.runFinished, (slot, False, callback))

	def runPlugin(self, install, callback):
		"""Looks up the newest version of this plugin, or installs it. Nothing else runs meanwhile: opkg takes a lock."""
		self.busy = True
		if install:
			self.addJob()  # So openATV asks before it restarts or switches off during the installation.
		command = f"python3 {quote(RUNNER)} plugin --current {quote(installedVersion())}{' --install' if install else ''}"
		self.console.ePopen(command, self.pluginFinished, callback)

	def pluginFinished(self, data, retval, callback):
		self.busy = False
		self.endJob()
		result = parseResult(data)
		if result["status"] == "error":  # Only the debug log: the run log would show it as a run of its own.
			for line in (data or "").strip().splitlines()[-8:]:
				print(f"[ATVAutoUpdate] Plugin update: {line}")
		callback(result)

	def runHelper(self, mode, finished, extraArgs):
		command = f"python3 {quote(RUNNER)} run --box {quote(boxName())} {runnerOptions()} {mode}".rstrip()
		self.console.ePopen(command, finished, extraArgs)

	def addJob(self):
		self.job = UpdateJob()
		job_manager.AddJob(self.job)

	def endJob(self):
		if self.job:
			self.job.done()
			self.job = None

	# --- Backup before an update ---

	def checkedForBackup(self, data, retval, extraArgs):
		slot, callback = extraArgs
		result = parseResult(data)
		if result["status"] != "available":
			self.runFinished(data, retval, (slot, False, callback))  # Nothing to back up for.
			return
		chosen = cfg.backupDrive.value
		drive = findDrive(chosen)
		if not drive:
			log("No drive for the backup." if chosen == "auto" else f"No drive for the backup: {chosen} is missing or full.")
			self.backupFailed(slot, "no_backup_drive", "No drive for the backup", callback)
			return
		log(f"Creating a backup on {drive} before the update.")
		before = zips(drive)
		self.closeBackupScreen()
		try:
			self.backupScreen, commands = writeScript(self.session, drive)
		except Exception as err:  # openATV without this screen.
			log(f"openATV's image backup is not available: {err}")
			commands = []
		if commands:
			self.console.ePopen("; ".join(commands), self.backupFinished, (slot, callback, drive, before, time()))
		else:
			log("The backup failed: openATV did not start it.")
			self.backupFailed(slot, "backup_failed", "The backup failed", callback)

	def backupFinished(self, data, retval, extraArgs):
		slot, callback, drive, before, started = extraArgs
		self.closeBackupScreen()
		path = newBackup(drive, before)  # openATV's script ends without an error even when it failed.
		if not path:
			log("The backup failed.")
			for line in (data or "").strip().splitlines()[-8:]:
				log(f"  {line}")
			self.backupFailed(slot, "backup_failed", "The backup failed", callback)
			return
		minutes, seconds = divmod(int(time() - started), 60)
		log(f"Backup finished: {basename(path)} ({getsize(path) // (1024 * 1024)} MB, {minutes} min {seconds} s)")
		updateState(backups=prune(loadState().get("backups", []) + [path], int(cfg.backups.value)))
		self.backupSlot = slot
		self.endJob()
		if slot is not None and not self.slotStillOpen(slot):
			self.busy = False  # The slot stays open, so switching the automatic updates on again in time still installs.
			self.lastBlock = {"code": "window_over", "message": REASONS["window_over"]} if cfg.enabled.value and not cfg.dryrun.value else {}
			log("The time window is over or the settings changed during the backup, so nothing is installed now.")
			return
		if slot is not None:  # Someone may have switched the receiver on in the meantime.
			reason = self.blockReason()
			if reason:
				self.busy = False
				self.setBlock(reason, "Backup done, update waiting")
				return
		self.runStarted = time()
		self.addJob()
		self.install(slot, callback)

	def slotStillOpen(self, slot):
		hour, minute = cfg.time.value
		return cfg.enabled.value and not cfg.dryrun.value and current_slot(time(), selectedDays(), hour, minute, int(cfg.window.value) * 3600) == slot

	def backupFailed(self, slot, code, message, callback):
		self.busy = False
		self.closeBackupScreen()
		self.endJob()
		result = {"status": "error", "code": code, "message": message, "packages": []}
		if slot is not None:
			self.finishSlot(slot, result)
		if callback:
			callback(result)

	def closeBackupScreen(self):
		if self.backupScreen:
			self.session.deleteDialog(self.backupScreen)
			self.backupScreen = None

	# --- Result of a run ---

	def runFinished(self, data, retval, extraArgs):
		slot, dryRun, callback = extraArgs
		self.busy = False
		self.endJob()
		result = parseResult(data)
		status = result["status"]
		if self.tookSnapshot and not needsRestart(result):
			updateState(selfcheck=None)  # Nothing was installed.
		if status in SUCCESS:
			updateState(lastSuccess=int(time()))
		if status == "updated":
			duration = int(time() - self.runStarted)
			log(f"The update took {duration // 60} min {duration % 60} s.")
			updateState(durations=(loadState().get("durations", []) + [duration])[-KEEP_DURATIONS:])
		if slot is not None:
			if status in ("blocked", "retry"):
				log(f"{result['message']}, trying again in {RETRY_SECONDS // 60} minutes.")
				self.lastBlock = result
				self.nextTry = time() + RETRY_SECONDS
				return
			self.finishSlot(slot, result)
			if needsRestart(result) and not dryRun and cfg.reboot.value:
				self.rebootPending = True
				self.tryReboot()
		if callback:
			callback(result)

	# --- After the restart ---

	def selfCheck(self):
		self.checkAt = 0
		before = loadState().get("selfcheck")
		if not before:
			return
		updateState(selfcheck=None)
		problems = compare(before, pluginErrors(), crashFolder())
		for kind, name in problems:
			log(f"Self-check problem ({kind}): {name}")
		if not problems:
			log("Self-check after the update: all fine.")
			return
		log(f"Self-check after the update: {len(problems)} problem(s).")
		if cfg.notice.value:
			updateState(notice={"code": "selfcheck", "args": problems, "message": "The self-check found problems"})

	# --- Restart and switching off ---

	def tryReboot(self):
		reason = self.blockReason()
		if reason:
			self.setBlock(reason, "Restart pending, waiting")
			return
		self.rebootPending = False
		self.lastBlock = {}
		if self.wokeForUpdate:
			self.backToDeepStandby()  # A cold start from deep standby loads the new software anyway.
		else:
			try:
				with open(REBOOT_FLAG, "w") as fd:
					fd.write(str(int(time())))
			except OSError as err:  # Without the flag the receiver would start active and switch the TV on.
				removeFile(REBOOT_FLAG)  # A full flash leaves an empty one, which would count for the next start.
				log(f"No restart after the update: cannot write {REBOOT_FLAG}: {err}")
				if cfg.notice.value:
					updateState(notice={"code": "no_restart", "message": "The receiver did not restart after the update"})
				return
			log("Restarting the receiver after the update.")
			self.session.open(TryQuitMainloop, retvalue=QUIT_REBOOT)

	def backToDeepStandby(self):
		if not self.wokeForUpdate or self.enforcing:
			return
		if not Screens.Standby.inStandby or Screens.Standby.inTryQuitMainloop:
			return
		if self.checkAt:
			return  # The self-check still has to run.
		if self.blockReason() in ("updating", "recording", "streaming", "jobs"):
			return  # openATV 7.6 would cut them off. The next tick tries again.
		self.wokeForUpdate = False
		log("Done, switching back to deep standby.")
		silenceDeepStandby()
		self.session.open(TryQuitMainloop, retvalue=QUIT_SHUTDOWN)


def lastRunText():
	result = loadState().get("lastResult")
	if not result:
		return _("Last run: never")
	return _("Last run (%(time)s): %(result)s") % {"time": formatTime(loadState().get("lastRun", 0)), "result": describe(result)}


def nextRunText():
	if not cfg.enabled.value:
		return _("Automatic updates are switched off.")
	hour, minute = cfg.time.value
	upcoming = next_slot(time(), selectedDays(), hour, minute)
	return _("Next run: %s") % formatTime(upcoming) if upcoming else _("No day is selected.")


class AutoUpdateSetup(Setup):
	"""openATV's own setup screen, so it looks like the rest of the active skin."""

	def __init__(self, session):
		cfg.backupDrive.offer(cfg.backupDrive.value)  # A stick may have come or gone since the start.
		Setup.__init__(self, session, "ATVAutoUpdate", plugin="Extensions/ATVAutoUpdate", PluginLanguageDomain=PluginLanguageDomain)
		self["key_yellow"] = StaticText(_("Check now"))
		self["key_blue"] = StaticText(_("More"))
		self["extraActions"] = ActionMap(["ColorActions"], {
			"yellow": self.checkNow,
			"blue": self.more,
		}, -2)
		self.onLayoutFinish.append(self.selectionChanged)

	def selectionChanged(self):
		Setup.selectionChanged(self)
		self.setFootnote(nextRunText())  # Always visible under the list, follows unsaved changes.
		current = self["config"].getCurrent()
		if current and len(current) > 1 and current[1] in (cfg.backup, cfg.backupDrive):
			drive = findDrive(cfg.backupDrive.value)
			target = _("Backups go to %s.") % join(drive, "images") if drive else _("No suitable drive found.")
			self["description"].setText(f"{target}\n\n{self['description'].getText()}".strip())
		if current and len(current) > 1 and current[1] is cfg.enabled:
			# The first item also shows the last run; on the others the help text needs the room.
			# The result goes first, because the skin cuts off long texts at the bottom.
			self["description"].setText(f"{lastRunText()}\n\n{self['description'].getText()}".strip())

	def checkNow(self):
		if updater.busy:
			self.session.open(MessageBox, _("An update run is already in progress."), MessageBox.TYPE_INFO, timeout=5)
			return
		self.setFootnote(_("Checking the feed, please wait..."))
		updater.startRun(None, dryRun=True, callback=self.checkDone)

	def closedMeanwhile(self, result):
		"""A run can outlast this screen. openATV empties a closed screen, so the result goes on the TV."""
		if getattr(self, "session", None):
			return False
		Tools.Notifications.AddPopup(describe(result), MessageBox.TYPE_INFO, -1, "ATVAutoUpdate")
		if needsRestart(result) and cfg.reboot.value:
			updater.rebootPending = True  # Nobody left to ask, so restart in the next standby.
		return True

	def checkDone(self, result):
		if self.closedMeanwhile(result):
			return
		self.selectionChanged()
		text = describe(result)
		if result["packages"]:
			text += "\n\n" + "\n".join(result["packages"][:20])
		self.session.open(MessageBox, text, MessageBox.TYPE_INFO)

	def more(self):
		self.session.openWithCallback(self.moreChosen, AutoUpdateMore)

	def moreChosen(self, action=None):
		"""Only "Update now" and "Update the plugin" come back here: their results belong to this screen."""
		if action not in ("update", "plugin"):
			return
		if self.updateRunning():
			return
		if action == "plugin":
			self.setFootnote(_("Looking for a new version..."))
			updater.runPlugin(False, self.pluginFound)
		else:
			self.session.openWithCallback(self.updateConfirmed, MessageBox, _("Check the traffic light and install all updates now?"), MessageBox.TYPE_YESNO)

	def updateRunning(self):
		if updater.busy:
			self.session.open(MessageBox, _("An update run is already in progress."), MessageBox.TYPE_INFO, timeout=5)
		return updater.busy

	def pluginFound(self, result):
		if self.closedMeanwhile(result):
			return
		self.selectionChanged()
		if result["code"] == "plugin_latest" and installedVersion() != VERSION:
			updater.offerRestart(again=True)  # An earlier question was declined: this version is not running yet.
		elif result["code"] == "plugin_available":
			self.session.openWithCallback(self.pluginConfirmed, MessageBox, describe(result) + "\n\n" + _("Download and install it now?"), MessageBox.TYPE_YESNO)
		else:
			self.session.open(MessageBox, describe(result), MessageBox.TYPE_INFO)

	def pluginConfirmed(self, answer):
		if answer and not self.updateRunning():
			self.setFootnote(_("Installing the new version..."))
			updater.runPlugin(True, self.pluginInstalled)

	def pluginInstalled(self, result):
		if result["status"] == "updated":
			if getattr(self, "session", None):
				self.selectionChanged()
			updater.offerRestart()  # Asks on whichever screen is up, also when this one is gone.
		elif not self.closedMeanwhile(result):
			self.selectionChanged()
			self.session.open(MessageBox, describe(result), MessageBox.TYPE_INFO)

	def updateConfirmed(self, answer):
		if answer and not self.updateRunning():
			self.setFootnote(_("Backing up and updating, this takes a while...") if cfg.backup.value else _("Updating, please wait..."))
			updater.startRun(None, dryRun=False, callback=self.updateDone)

	def updateDone(self, result):
		if self.closedMeanwhile(result):
			return
		self.selectionChanged()
		if result["status"] == "updated":
			self.session.openWithCallback(self.rebootConfirmed, MessageBox, describe(result) + "\n\n" + _("Restart the receiver now?"), MessageBox.TYPE_YESNO)
		else:
			self.session.open(MessageBox, describe(result), MessageBox.TYPE_INFO)

	def rebootConfirmed(self, answer):
		if answer:
			self.session.open(TryQuitMainloop, retvalue=QUIT_REBOOT)


class AutoUpdateMore(Setup):
	"""The "More" page: openATV's setup screen again, so every entry is explained on the right."""

	def __init__(self, session):
		Setup.__init__(self, session, "ATVAutoUpdateMore", plugin="Extensions/ATVAutoUpdate", PluginLanguageDomain=PluginLanguageDomain)
		self["key_red"] = StaticText(_("Close"))
		self["key_green"] = StaticText(_("Open"))

	def formatItemDescription(self, item, itemDescription, data=None):
		return itemDescription  # No "(Default: ...)": these entries have no value.

	def keySelect(self):
		current = self["config"].getCurrent()
		entry = current[1] if current else None
		if entry is cfg.moreLog:
			self.session.open(AutoUpdateLog)
		elif entry is cfg.moreUpdate:
			self.close("update")
		elif entry is cfg.morePlugin:
			self.close("plugin")
		elif entry is cfg.moreAbout:
			self.session.open(MessageBox, aboutText(), MessageBox.TYPE_INFO, title=_("About ATV AutoUpdate"))

	keyOK = keySelect  # Older images call it this way.

	def keySave(self):
		self.keySelect()

	def keyCancel(self):
		self.close()


RUN_TITLES = {
	"Update run": N_("Update run"),
	"Update run (test mode)": N_("Test run"),
}


GREEN, GREY, YELLOW, RED = 0x60C060, 0xA0A0A0, 0xF0C040, 0xFF6060
COLORS = {"updated": GREEN, "uptodate": GREY, "available": YELLOW, "light": YELLOW, "list_failed": YELLOW, "download_failed": YELLOW, "skipped": YELLOW}  # The rest is red.
OVERVIEW_INDENT = 19  # Characters. The console layout shows about 75 per line.
OVERVIEW_WIDTH = 50


def readLog():
	try:
		with open(LOG_FILE, errors="replace") as fd:
			return fd.read().splitlines()
	except OSError:
		return []


def reasonFromText(text):
	"""The logged English reason back as a result that describe() can translate."""
	for code, reason in REASONS.items():
		if text == reason:
			return {"code": code}
	for light in (*LIGHTS, "unknown"):
		if text == f"Feed traffic light is {light}":
			return {"code": "light", "args": [light]}
	for code, message in (("list_failed", "Could not read the package list"), ("download_failed", "Downloading the updates failed")):
		if text == message:
			return {"code": code}
	return {"message": text}


def overviewText(foreground=0xFFFFFF):
	"""The short log: one colored result per night, newest first."""
	out = []
	for entry in overview(readLog()):
		result = {"code": entry["code"], "args": entry["args"]}
		if entry["code"] == "skipped":
			result["reason"] = reasonFromText(entry["args"][0])
		text = describe(result)
		if "since" in entry:
			text = _("Up to date since %s") % entry["since"].strftime("%a %d.%m.")
		if entry["test"]:
			text = _("Test run: %s") % text
		details = []
		checked = []
		if entry["check"] is not None:
			checked = [f"{_('Self-check:')} {describeProblem(*problem)}" for problem in entry["check"]] or [_("Self-check: all fine.")]
		if entry["code"] == "updated":
			if entry["image"]:
				details.append(_("openATV %(version)s, built on %(date)s") % {"version": entry["image"][0], "date": entry["image"][1]})
			times = []
			if entry["seconds"] is not None:
				minutes, seconds = divmod(entry["seconds"], 60)
				times.append(_("Duration: %s") % (f"{minutes} min {seconds} s" if minutes else f"{seconds} s"))
			if entry["restarted"]:
				times.append(_("Restarted: %s") % entry["restarted"].strftime("%H:%M"))
			if times:
				details.append(", ".join(times))
			if entry["backup"]:
				details.append(_("Backup saved before the update."))
		lines = wrap(text, OVERVIEW_WIDTH)
		out.append(f"{color(foreground)}{entry['start'].strftime('%a %d.%m.  %H:%M').ljust(OVERVIEW_INDENT)}{color(COLORS.get(entry['code'], RED))}{lines[0]}")
		out.extend(" " * OVERVIEW_INDENT + line for line in lines[1:])
		out.extend(f"{color(foreground)}{' ' * OVERVIEW_INDENT}{line}" for detail in details + checked for line in wrap(detail, OVERVIEW_WIDTH))
		out.append("")
	return "\n".join(out).rstrip() or _("No update run yet.")


def color(rgb):
	return f"\\c00{rgb & 0xFFFFFF:06x}"  # openATV's code for the text color, valid until the next one.


def logText(keep=400):
	"""The whole log grouped into runs, newest run first, each with a date header."""
	out = []
	for run in reversed(runs(readLog()[-keep:])):
		title = _(RUN_TITLES[run["title"]]) if run["title"] in RUN_TITLES else run["title"]
		out.append(f"{run['start']:%a %d.%m.%Y  %H:%M}  {title}".rstrip())
		out.extend(f"   {stamp:%H:%M:%S}  {text}" for stamp, text in run["lines"])
		out.append("")
	return "\n".join(out).rstrip() or _("The log is empty.")


class AutoUpdateLog(Screen):
	"""Uses the skin's console layout: framed, left aligned, fixed-width font."""

	def __init__(self, session):
		Screen.__init__(self, session)
		self.skinName = ["ATVAutoUpdateLog", "Console"]
		self.setTitle(_("ATV AutoUpdate log"))
		self.details = False
		self["text"] = ScrollLabel()
		self["key_red"] = StaticText(_("Close"))
		self["key_green"] = StaticText()
		self["key_yellow"] = StaticText()
		self["key_blue"] = StaticText()
		self["actions"] = ActionMap(["OkCancelActions", "ColorActions", "DirectionActions"], {
			"ok": self.close,
			"cancel": self.close,
			"red": self.close,
			"yellow": self.toggleDetails,
			"up": self["text"].pageUp,
			"down": self["text"].pageDown,
			"left": self["text"].pageUp,
			"right": self["text"].pageDown,
		}, -1)
		self.onLayoutFinish.append(self.showLog)

	def showLog(self):
		self["key_yellow"].setText(_("Overview") if self.details else _("Details"))
		self["text"].setText(logText() if self.details else overviewText(self["text"].getForegroundColor()))

	def toggleDetails(self):
		self.details = not self.details
		self.showLog()


def sessionStart(reason, session=None, **kwargs):
	global updater
	if reason == 0 and session and updater is None:
		updater = AutoUpdater(session)


def wakeupTime():
	# openATV asks for this before it tells a removed plugin to stop.
	if not (cfg.enabled.value and cfg.wakeup.value and exists(RUNNER)) or time() < CLOCK_VALID:
		return -1  # With an unset clock the next slot would lie in 1970.
	hour, minute = cfg.time.value
	slot = next_slot(time() + 300, selectedDays(), hour, minute)
	if slot is None:
		return -1
	updateState(plannedWakeup=int(slot))
	return int(slot)


def installedVersion():
	"""The version on disk. After an update it is newer than VERSION until the GUI restarts."""
	try:
		with open(join(dirname(__file__), "plugin.py")) as fd:
			return next((line.split('"')[1] for line in fd if line.startswith("VERSION = ")), VERSION)
	except OSError:
		return VERSION


def afterInstall():
	"""openATV rereads the plugin list after an installation, but does not call sessionStart then."""
	from Screens.InfoBar import InfoBar
	if updater is None and InfoBar.instance:
		sessionStart(0, InfoBar.instance.session)
		updater.offerSetup()
	if updater:
		updater.offerRestart()


def autoStart(reason, **kwargs):
	"""openATV calls this with reason 1 when the plugin was removed and when the GUI ends."""
	global updater
	if reason == 1 and not exists(RUNNER):
		# The postrm script deletes our lines from the settings file, but a running GUI writes them back.
		for setting in cfg.dict().values():
			setting.value = setting.default
			setting.save()
		configfile.save()
		if updater:
			updater.stop()
			updater = None


def openSetup(session, **kwargs):
	sessionStart(0, session)  # Does nothing when the updater already runs.
	session.open(AutoUpdateSetup)


def Plugins(**kwargs):
	if not plugins.firstRun:
		afterInstall()
	elif startedByUs():
		skipCec(True)  # Here and not in sessionStart: Navigation switches the TV on before that.
		holdReceiver(True)
	return [
		PluginDescriptor(where=PluginDescriptor.WHERE_AUTOSTART, fnc=autoStart),
		PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=sessionStart, wakeupfnc=wakeupTime),
		PluginDescriptor(name="ATV AutoUpdate", description=_("Automatic online updates on a schedule"), where=PluginDescriptor.WHERE_PLUGINMENU, icon=iconName(), fnc=openSetup),
	]
