"""Statistics contracts without a display, live processes or personal data."""
import unittest
from datetime import date

from ui.stats import StatRow, history_rows, preset_range, sort_rows, today_rows, validate_range


class StatsLogicTests(unittest.TestCase):
    def test_today_summary_excludes_disabled_and_keeps_zero_count_apps(self):
        rows = today_rows({"a.exe": 12, "b.exe": 2, "disabled.exe": 80},
                          {"a.exe": "Alpha", "b.exe": "Beta", "c.exe": "Gamma"}, {"b.exe"})
        self.assertEqual([(row.process, row.count, row.running) for row in rows],
                         [("a.exe", 12, False), ("b.exe", 2, True), ("c.exe", 0, False)])
        self.assertEqual(sum(row.count for row in rows), 14)
        self.assertEqual(sum(row.count > 0 for row in rows), 2)
        self.assertEqual(today_rows({"a.exe": 12}, {}, set()), [])

    def test_history_retains_removed_apps_and_resolves_current_names(self):
        rows = history_rows({"removed.exe": 10, "a.exe": 2}, {"a.exe": {"display_name": "Renamed"}})
        self.assertEqual(rows[0], StatRow("removed.exe", "removed.exe", 10))
        self.assertEqual(rows[1], StatRow("a.exe", "Renamed", 2))

    def test_numeric_sort_and_deterministic_ties(self):
        rows = [StatRow("b.exe", "Beta", 10), StatRow("a.exe", "Alpha", 2), StatRow("c.exe", "Gamma", 10, True)]
        self.assertEqual([row.count for row in sort_rows(rows, "count", False)], [2, 10, 10])
        self.assertEqual([row.process for row in sort_rows(rows, "count", True)], ["b.exe", "c.exe", "a.exe"])
        self.assertEqual(sort_rows(rows, "status", True)[0].process, "c.exe")
        self.assertEqual(sort_rows(rows, "display_name", False)[0].name, "Alpha")

    def test_strict_dates_leap_days_and_reversed_ranges(self):
        self.assertEqual(validate_range("2024-02-29", "2024-03-01"), ("2024-02-29", "2024-03-01"))
        for start, end in [("", "2024-01-01"), ("2024-1-01", "2024-01-02"),
                           ("20240101", "2024-01-02"), ("2023-02-29", "2023-03-01"),
                           ("2024-02-01", "2024-01-31"), ("2024-01-01", "2024-13-01")]:
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                validate_range(start, end)

    def test_presets_are_inclusive_and_all_does_not_truncate_old_data(self):
        today = date(2026, 12, 12)
        self.assertEqual(preset_range(0, today), ("2026-12-12", "2026-12-12"))
        self.assertEqual(preset_range(3, today), ("2026-12-10", "2026-12-12"))
        self.assertEqual(preset_range(7, today), ("2026-12-06", "2026-12-12"))
        self.assertEqual(preset_range(-1, today, ("1998-01-01", "2027-01-01", "invalid")),
                         ("1998-01-01", "2027-01-01"))


if __name__ == "__main__":
    unittest.main()
