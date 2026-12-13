"""Schedule math. Pure Python, no Enigma2 imports, so it can be tested anywhere."""
from datetime import datetime, timedelta

DAY_PRESETS = {
	"daily": (0, 1, 2, 3, 4, 5, 6),
	"weekdays": (0, 1, 2, 3, 4),
	"weekend": (5, 6),
}


def _days(days):
	"""A preset name or the weekday numbers themselves (0 = Monday)."""
	return DAY_PRESETS[days] if isinstance(days, str) else tuple(days)


def _slot(day, hour, minute):
	return datetime(day.year, day.month, day.day, hour, minute).timestamp()


def current_slot(now, days, hour, minute, window):
	"""Return the most recent scheduled time that is <= now and less than
	`window` seconds ago, or None when no slot is open right now."""
	days = _days(days)
	today = datetime.fromtimestamp(now).date()
	for back in range(8):
		day = today - timedelta(days=back)
		if day.weekday() not in days:
			continue
		slot = _slot(day, hour, minute)
		if slot <= now:
			return slot if now < slot + window else None
	return None


def next_slot(now, days, hour, minute):
	"""Return the first scheduled time that is later than now."""
	days = _days(days)
	today = datetime.fromtimestamp(now).date()
	for ahead in range(8):
		day = today + timedelta(days=ahead)
		if day.weekday() not in days:
			continue
		slot = _slot(day, hour, minute)
		if slot > now:
			return slot
	return None
