"""Real Tk statistics interactions; configuration and system calls are isolated."""
import json
import tempfile
import tkinter as tk
import unittest
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PIL import ImageTk

from config import ConfigError, ConfigManager
from ui.date_picker import DatePicker
from ui.history import HistoryPage
from ui.stats import RankingTable, StatRow
from ui.theme import setup_styles
from ui.today import TodayPage
from ui_motion import Motion


class StatsPageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.file = Path(self.temp.name) / "data.json"
        self.file.write_text(json.dumps({"watchlist": {
            "a.exe": {"display_name": "Alpha", "enabled": True, "is_default": False},
            "b.exe": {"display_name": "Beta", "enabled": True, "is_default": False}},
            "counts": {date.today().isoformat(): {"a.exe": 12, "b.exe": 2},
                       "1998-01-01": {"removed.exe": 3}},
            "settings": {"minimize_to_tray": False}}), encoding="utf-8")
        self.config = ConfigManager(str(self.file))
        self.root = tk.Tk()
        self.root.geometry("640x420")
        self.root.motion = Motion(self.root, lambda: True)
        setup_styles(self.root)
        self.errors = []
        self.root.report_callback_exception = lambda *args: self.errors.append(args)
        self.running = patch("windows_apps.running_names", return_value={"b.exe"})
        self.running_mock = self.running.start()

    def tearDown(self):
        self.root.motion.finish_all()
        self.root.destroy()
        self.running.stop()
        self.temp.cleanup()
        self.assertEqual(self.errors, [])

    def mount(self, page):
        page.pack(fill=tk.BOTH, expand=True)
        self.root.update()
        return page

    def test_today_incremental_identity_one_snapshot_selection_and_bar_cache(self):
        page = self.mount(TodayPage(self.root, self.config, self.root.motion))
        page.refresh()
        self.assertEqual(page.total_label.cget("text"), "14")
        self.assertIn("2/", page.summary_label.cget("text"))
        self.assertTrue(page.launch_button.instate(["disabled"]))
        page.tree.selection_set("b.exe")
        page.tree.focus("b.exe")
        self.root.update()
        self.assertFalse(page.launch_button.instate(["disabled"]))
        old_image = page.tree.item("a.exe", "image")
        self.running_mock.reset_mock()
        with patch.object(page.tree, "insert", wraps=page.tree.insert) as insert, patch.object(page.tree, "delete", wraps=page.tree.delete) as delete:
            page.refresh()
            insert.assert_not_called()
            delete.assert_not_called()
        self.running_mock.assert_called_once_with()
        self.assertEqual(page.tree.selection(), ("b.exe",))
        self.assertEqual(page.tree.focus(), "b.exe")
        self.assertEqual(page.tree.item("a.exe", "image"), old_image)
        self.assertEqual(page.tree.item("a.exe", "values")[-1], "未运行")
        self.assertIn("运行中", page.tree.item("b.exe", "values")[-1])
        self.assertTrue(page.tree.item("a.exe", "image"))
        page.table.sort_by("count")
        self.assertEqual(page.tree.get_children()[-1], "a.exe")
        self.assertIn("▲", page.tree.heading("count", "text"))

    def test_explicit_sort_keeps_the_selected_app_visible(self):
        table = self.mount(RankingTable(self.root, status=True))
        table.update_rows([StatRow(f"app{i:02}.exe", f"App {i:02}", 45 - i)
                           for i in range(45)])
        self.root.update()
        item = "app00.exe"
        table.tree.selection_set(item)
        table.tree.focus(item)
        self.assertTrue(table.tree.bbox(item))
        table.sort_by("count")
        self.root.update()
        self.assertEqual(table.tree.selection(), (item,))
        self.assertTrue(table.tree.bbox(item), "sorting should not scroll the selected app out of view")

    def test_hidden_refresh_skips_process_scan_and_updates_number(self):
        page = self.mount(TodayPage(self.root, self.config, self.root.motion))
        page.refresh()
        self.root.withdraw()
        self.root.update()
        self.config.record_launch("a.exe")
        self.running_mock.reset_mock()
        page.refresh()
        self.running_mock.assert_not_called()
        self.assertEqual(page.total_label.cget("text"), "15")
        self.assertFalse(self.root.motion.jobs)

    def test_launch_uses_selected_row_and_double_click_uses_pointer_row(self):
        page = self.mount(TodayPage(self.root, self.config, self.root.motion))
        page.refresh()
        page.tree.selection_set("a.exe")
        with patch("windows_apps.focus_or_launch", return_value=True) as launch:
            page.launch_selected()
            launch.assert_called_once_with("a.exe", "")
            self.root.update()
            bounds = page.tree.bbox("b.exe")
            page._double_click(SimpleNamespace(x=bounds[0] + bounds[2] // 2, y=bounds[1] + bounds[3] // 2))
            self.assertEqual(launch.call_args.args[0], "b.exe")

    def test_history_validation_retains_query_and_drafts_refresh_names_and_reset(self):
        page = self.mount(HistoryPage(self.root, self.config, self.root.motion))
        page.refresh()
        self.assertIn("14 次", page.summary_label.cget("text"))
        self.assertTrue(page.tree.exists("a.exe"))
        page.date_vars[0].set("2026-99-99")
        self.assertFalse(page.query())
        self.assertTrue(page.entry_start.instate(["invalid"]))
        self.assertTrue(page.tree.exists("a.exe"))
        self.config.rename_display("a.exe", "Renamed")
        page.refresh()
        self.assertEqual(page.entry_start.get(), "2026-99-99")
        self.assertEqual(page.tree.item("a.exe", "values")[1], "Renamed")
        page.date_vars[0].set(date.today().isoformat())
        self.assertFalse(page.entry_start.instate(["invalid"]))
        self.assertTrue(page.query())
        self.config.reset_all()
        page.refresh()
        self.root.update()
        self.assertEqual(page.tree.get_children(), ())
        self.assertTrue(page.table.empty.winfo_ismapped())

    def test_history_all_keeps_removed_older_application_and_preset_selection(self):
        page = self.mount(HistoryPage(self.root, self.config, self.root.motion))
        page.quick_query(-1)
        self.assertEqual(page.preset_var.get(), -1)
        self.assertEqual(page.entry_start.get(), "1998-01-01")
        self.assertTrue(page.tree.exists("removed.exe"))
        page.date_vars[0].set("2000-01-01")
        self.assertEqual(page.preset_var.get(), -99)

    def test_active_preset_advances_at_midnight_without_overwriting_draft(self):
        page = self.mount(HistoryPage(self.root, self.config, self.root.motion))
        today = date.today()
        tomorrow = today + timedelta(days=1)

        class Tomorrow(date):
            @classmethod
            def today(cls):
                return tomorrow

        with patch("ui.stats.date", Tomorrow):
            page.refresh()
            self.assertEqual(page.entry_end.get(), tomorrow.isoformat())
            self.assertEqual(page.entry_start.get(), (tomorrow - timedelta(days=6)).isoformat())
            page.date_vars[0].set("unfinished")
            page.refresh()
            self.assertEqual(page.entry_start.get(), "unfinished")
            self.assertEqual(page._committed_range[1], tomorrow.isoformat())

    def test_reset_confirmation_and_persistence_failure_keep_data(self):
        reports = []
        page = self.mount(TodayPage(self.root, self.config, self.root.motion,
                                   report=lambda message, error=False: reports.append((message, error))))
        page.refresh()
        with patch("ui.today.DarkDialog", return_value=SimpleNamespace(result=False)):
            page.reset_today()
            self.assertEqual(self.config.get_today_counts()["a.exe"], 12)
        with patch("ui.today.DarkDialog", return_value=SimpleNamespace(result=True)), patch.object(self.config, "reset_today", side_effect=ConfigError("disk full")):
            page.reset_today()
            self.assertEqual(self.config.get_today_counts()["a.exe"], 12)
            self.assertTrue(reports[-1][1])
        with patch("ui.today.DarkDialog", return_value=SimpleNamespace(result=True)):
            self.running_mock.reset_mock()
            page.reset_today()
            self.assertEqual(self.config.get_today_counts(), {})
            self.assertEqual(page.total_label.cget("text"), "0")
            self.running_mock.assert_called_once_with()

    def test_launch_failure_has_recoverable_path_guidance(self):
        page = self.mount(TodayPage(self.root, self.config, self.root.motion))
        page.refresh()
        page.tree.selection_set("a.exe")
        with patch("windows_apps.focus_or_launch", side_effect=OSError("unavailable")), patch("ui.today.DarkDialog") as dialog:
            page.launch_selected()
            self.assertIn("关联启动路径", dialog.call_args.args[2])

    def test_low_count_bar_does_not_inflate_to_round_cap_width(self):
        table = self.mount(RankingTable(self.root))
        empty = ImageTk.getimage(table._bar(0, 100))
        low = ImageTk.getimage(table._bar(1, 100))
        middle = low.height // 2
        different = [x for x in range(low.width) if low.getpixel((x, middle)) != empty.getpixel((x, middle))]
        self.assertTrue(different)
        self.assertLessEqual(max(different), 3)

    def test_table_empty_and_scroll_retention_sort_numeric(self):
        table = self.mount(RankingTable(self.root))
        rows = [StatRow(f"p{index}.exe", f"App {index:02}", index) for index in range(40)]
        table.update_rows(rows)
        self.root.update()
        table.tree.yview_moveto(.3)
        position = table.tree.yview()[0]
        table.tree.selection_set("p12.exe")
        table.tree.focus("p12.exe")
        table.update_rows(rows)
        self.assertAlmostEqual(position, table.tree.yview()[0])
        self.assertEqual(table.tree.selection(), ("p12.exe",))
        self.assertEqual(table.tree.focus(), "p12.exe")
        self.assertEqual(table.tree.get_children()[0], "p39.exe")
        table.update_rows([])
        self.root.update()
        self.assertTrue(table.empty.winfo_ismapped())
        self.assertEqual(len(table._images), 0)

    def test_calendar_year_boundaries_and_selection(self):
        page = self.mount(HistoryPage(self.root, self.config, self.root.motion))
        picker = DatePicker(page, page.entry_start)
        picker._year, picker._month = 1, 1
        picker._draw_grid()
        picker._prev_month()
        self.assertEqual((picker._year, picker._month), (1, 1))
        self.assertTrue(picker.previous.instate(["disabled"]))
        picker._year, picker._month = 9999, 12
        picker._draw_grid()
        picker._next_month()
        self.assertEqual((picker._year, picker._month), (9999, 12))
        self.assertTrue(picker.next.instate(["disabled"]))
        picker._year, picker._month = 2024, 2
        picker._select(29)
        self.assertEqual(page.entry_start.get(), "2024-02-29")
        self.assertFalse(picker.top.winfo_exists())


if __name__ == "__main__":
    unittest.main()
