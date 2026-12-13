import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src" / "ATVAutoUpdate"))
from schedule import current_slot, next_slot  # noqa: E402


def ts(*args):
	return datetime(*args).timestamp()


HOUR = 3600
# 2026-12-16 is a Wednesday.


class ScheduleTest(unittest.TestCase):
	def test_slot_open_inside_window(self):
		self.assertEqual(current_slot(ts(2026, 12, 16, 3, 10), (2,), 3, 0, 3 * HOUR), ts(2026, 12, 16, 3, 0))

	def test_slot_closed_after_window(self):
		self.assertIsNone(current_slot(ts(2026, 12, 16, 6, 0), (2,), 3, 0, 3 * HOUR))

	def test_no_slot_before_time(self):
		self.assertIsNone(current_slot(ts(2026, 12, 16, 2, 59), (2,), 3, 0, 3 * HOUR))

	def test_wrong_day(self):
		self.assertIsNone(current_slot(ts(2026, 12, 17, 3, 10), (2,), 3, 0, 3 * HOUR))

	def test_daily_late_slot_crosses_midnight(self):
		# 23:30 slot with a 3 hour window is still open at 01:00 the next day.
		self.assertEqual(current_slot(ts(2026, 12, 17, 1, 0), "daily", 23, 30, 3 * HOUR), ts(2026, 12, 16, 23, 30))

	def test_weekend(self):
		self.assertEqual(current_slot(ts(2026, 12, 19, 4, 0), "weekend", 3, 0, 3 * HOUR), ts(2026, 12, 19, 3, 0))
		self.assertIsNone(current_slot(ts(2026, 12, 18, 4, 0), "weekend", 3, 0, 3 * HOUR))

	def test_chosen_days(self):
		tue_thu = (1, 3)
		self.assertEqual(current_slot(ts(2026, 12, 17, 3, 30), tue_thu, 3, 0, 3 * HOUR), ts(2026, 12, 17, 3, 0))
		self.assertIsNone(current_slot(ts(2026, 12, 16, 3, 30), tue_thu, 3, 0, 3 * HOUR))
		self.assertEqual(next_slot(ts(2026, 12, 17, 4, 0), tue_thu, 3, 0), ts(2026, 12, 22, 3, 0))

	def test_no_day_chosen(self):
		self.assertIsNone(current_slot(ts(2026, 12, 16, 3, 10), (), 3, 0, 3 * HOUR))
		self.assertIsNone(next_slot(ts(2026, 12, 16, 3, 10), (), 3, 0))

	def test_next_slot(self):
		self.assertEqual(next_slot(ts(2026, 12, 16, 3, 0), (2,), 3, 0), ts(2026, 12, 23, 3, 0))
		self.assertEqual(next_slot(ts(2026, 12, 16, 2, 0), (2,), 3, 0), ts(2026, 12, 16, 3, 0))
		self.assertEqual(next_slot(ts(2026, 12, 18, 12, 0), "weekdays", 3, 0), ts(2026, 12, 21, 3, 0))


if __name__ == "__main__":
	unittest.main()
