"""Application lifecycle and page interactions with isolated files and no OS writes."""
import tempfile
import threading
import time
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from config import ConfigManager, ConfigError
from gui import AppCounterGUI


class FakeMonitor:
    is_running = False
    last_error = ""

    def __init__(self):
        self.callbacks = []
        self.refresh_baseline = Mock()

    def add_callback(self, callback):
        self.callbacks.append(callback)

    def remove_callback(self, callback):
        self.callbacks.remove(callback)

    def start(self):
        self.is_running = True

    def stop(self):
        self.is_running = False


def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)


def button_named(widget, text):
    return next(child for child in descendants(widget)
                if child.winfo_class() == "TButton" and child.cget("text") == text)


class ShellTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.config = ConfigManager(Path(self.tmp.name) / "data.json")
        self.config.set_setting("minimize_to_tray", False)
        self.config.set_setting("reduce_motion", True)
        self.monitor = FakeMonitor()
        self.app = AppCounterGUI(self.config, self.monitor)
        self.root = self.app.root
        self.errors = []
        self.root.report_callback_exception = lambda *args: self.errors.append(args)
        self.wait(160)

    def tearDown(self):
        if not self.app._closing:
            for child in self.root.winfo_children():
                if isinstance(child, tk.Toplevel):
                    child.destroy()
            self.app._quit_app()
        self.tmp.cleanup()
        self.assertEqual(self.errors, [])

    def wait(self, milliseconds=130):
        self.root.after(milliseconds, self.root.quit)
        self.root.mainloop()

    def wait_until(self, predicate, timeout_ms=2500):
        deadline = time.monotonic() + timeout_ms / 1000

        def check():
            if predicate() or time.monotonic() >= deadline:
                self.root.quit()
            else:
                self.root.after(2, check)

        self.root.after_idle(check)
        self.root.mainloop()
        self.assertTrue(predicate(), "Timed out waiting for observable Tk geometry")

    def open_manage(self):
        self.app.notebook.select(self.app.manage)
        self.wait()

    def test_worker_events_coalesce_and_hidden_window_does_not_refresh(self):
        with patch.object(self.app.today, "refresh", wraps=self.app.today.refresh) as refresh:
            thread = threading.Thread(target=lambda: [self.app._on_app_launched("qq.exe", "QQ") for _ in range(20)])
            thread.start()
            thread.join(1)
            self.assertFalse(thread.is_alive())
            self.wait()
            self.assertEqual(refresh.call_count, 1)
            refresh.reset_mock()
            self.root.withdraw()
            self.app._on_app_launched("qq.exe", "QQ")
            self.wait()
            refresh.assert_not_called()
            self.app._show_window()
            self.wait()
            self.assertEqual(refresh.call_count, 1)

    def test_notification_setting_only_controls_status_feedback(self):
        self.config.set_setting("show_notifications", False)
        self.app.report("unchanged")
        self.app._on_app_launched("qq.exe", "QQ")
        self.wait()
        self.assertEqual(self.app._feedback, "unchanged")
        self.config.set_setting("show_notifications", True)
        self.app._on_app_launched("qq.exe", "QQ")
        self.wait()
        self.assertEqual(self.app._feedback, "已记录：QQ")

    def test_manage_toggle_preserves_keyboard_action_focus(self):
        self.open_manage()
        key = ("qq.exe", 0)
        button = self.app.manage._action_buttons[key]
        button.focus_force()
        button.invoke()
        self.wait()
        self.assertFalse(self.config.watchlist["qq.exe"]["enabled"])
        self.assertEqual(self.root.focus_get(), self.app.manage._action_buttons[key])
        self.assertEqual(self.app.manage._action_buttons[key].cget("text"), "启用")

    def test_settings_keyboard_focus_reveals_lower_controls_at_minimum_size(self):
        width, height = self.root.minsize()
        self.root.geometry(f"{width}x{height}")
        self.app.notebook.select(self.app.settings)
        self.wait_until(lambda: self.root.winfo_width() == width and self.root.winfo_height() == height
                        and self.app.notebook.winfo_width() == self.root.winfo_width() - 20
                        and self.app.settings.list.canvas.winfo_width() > 1)
        button = button_named(self.app.settings, "清除全部历史")
        button.focus_force()
        canvas = self.app.settings.list.canvas
        self.wait_until(lambda: button.winfo_rooty() >= canvas.winfo_rooty()
                        and button.winfo_rooty() + button.winfo_height() <=
                        canvas.winfo_rooty() + canvas.winfo_height() + 1)
        self.assertGreaterEqual(button.winfo_rooty(), canvas.winfo_rooty())
        self.assertLessEqual(button.winfo_rooty() + button.winfo_height(),
                             canvas.winfo_rooty() + canvas.winfo_height() + 1)

    def test_resize_reveals_already_focused_setting_without_trapping_manual_scroll(self):
        self.app.notebook.select(self.app.settings)
        area = self.app.settings.list
        canvas = area.canvas
        self.wait_until(lambda: self.app.settings.winfo_viewable()
                        and canvas.winfo_width() > 1
                        and area.content.winfo_width() == canvas.winfo_width())
        button = button_named(self.app.settings, "清除全部历史")
        button.focus_force()
        self.wait_until(lambda: self.root.focus_get() == button)
        width, height = self.root.minsize()
        self.root.geometry(f"{width}x{height}")

        def settled():
            return (self.root.winfo_width() == width and self.root.winfo_height() == height
                    and self.app.notebook.winfo_width() == width - 20
                    and area.winfo_height() == self.app.settings.winfo_height() - 8
                    and canvas.winfo_height() == area.winfo_height()
                    and area.content.winfo_width() == canvas.winfo_width()
                    and area.content.winfo_y() == -round(canvas.canvasy(0))
                    and area._reveal_job is None
                    and self.root.focus_get() == button)

        self.wait_until(lambda: settled() and button.winfo_rooty() >= canvas.winfo_rooty()
                        and button.winfo_rooty() + button.winfo_height() <=
                        canvas.winfo_rooty() + canvas.winfo_height() + 1)
        # Use the scrollbar's actual Tcl command, not a direct canvas operation.
        # A queued focus reveal must not override this explicit user scroll.
        area.reveal(button)
        canvas.tk.call(area.scrollbar.cget("command"), "moveto", 0)
        self.assertIsNone(area._reveal_job)
        self.wait_until(lambda: settled() and canvas.yview()[0] == 0)
        self.assertEqual(canvas.yview()[0], 0)
        area.reveal(button)
        self.wait_until(lambda: settled() and canvas.yview()[0] > 0)
        area.reveal(button)
        canvas.event_generate("<MouseWheel>", delta=1200)
        self.assertIsNone(area._reveal_job)
        self.wait_until(lambda: settled() and canvas.yview()[0] == 0)
        self.assertEqual(canvas.yview()[0], 0)

    def test_ctrl_f_search_clear_and_empty_state(self):
        self.root.focus_force()
        self.root.event_generate("<Control-f>")
        self.wait()
        self.assertEqual(self.app.notebook.select(), str(self.app.manage))
        self.assertEqual(self.root.focus_get(), self.app.manage.search_entry)
        self.app.manage.search_var.set("absent-process")
        self.assertEqual(len(self.app.manage.list.content.winfo_children()), 1)
        self.assertIn("0 /", self.app.manage.result_label.cget("text"))
        self.app.manage.clear_button.invoke()
        self.assertGreater(len(self.app.manage.list.content.winfo_children()), 1)
        self.assertTrue(self.app.manage.clear_button.instate(["disabled"]))

    def test_scan_loading_failure_and_late_result_preserves_modal(self):
        self.open_manage()
        with patch.object(self.app.manage, "submit") as submit:
            self.app.manage.scan()
            self.app.manage.scan()
            self.assertTrue(self.app.manage.scan_button.instate(["disabled"]))
            submit.assert_called_once()
        self.app.manage.add_custom()
        dialog = next(child for child in self.root.winfo_children() if isinstance(child, tk.Toplevel))
        self.app.manage._scan_done({"sample.exe": {"display": "Sample", "path": "sample.exe"}})
        self.assertEqual(dialog.grab_current(), dialog)
        self.assertIsNotNone(self.app.manage._pending_scan)
        dialog.destroy()
        with patch.object(self.app.manage, "show_scan_dialog") as show:
            self.app.manage.show_pending_scan()
            show.assert_called_once()
        self.app.manage._scan_error(OSError("scan-denied"))
        self.assertIn("scan-denied", self.app._feedback)
        self.assertFalse(self.app.manage.scan_button.instate(["disabled"]))

    def test_duplicate_add_does_not_overwrite_and_return_keeps_error(self):
        self.open_manage()
        before = self.config.watchlist["qq.exe"]
        self.app.manage.add_custom()
        dialog = next(child for child in self.root.winfo_children() if isinstance(child, tk.Toplevel))
        entries = [child for child in descendants(dialog) if child.winfo_class() == "TEntry"]
        entries[0].insert(0, "QQ")
        entries[1].insert(0, "changed")
        button_named(dialog, "添加").invoke()
        entries[0].event_generate("<KeyRelease-Return>")
        self.assertTrue(entries[0].instate(["invalid"]))
        self.assertEqual(self.config.watchlist["qq.exe"], before)
        self.assertTrue(any("不能重复添加" in str(child.cget("text")) for child in descendants(dialog)
                            if child.winfo_class() == "TLabel"))

    def test_selected_exe_mismatch_and_explicit_association(self):
        self.open_manage()
        self.app.manage.add_custom()
        dialog = next(child for child in self.root.winfo_children() if isinstance(child, tk.Toplevel))
        entries = [child for child in descendants(dialog) if child.winfo_class() == "TEntry"]
        with patch("ui.manage.filedialog.askopenfilename", return_value="C:/Program Files/QQ/qq.exe"):
            button_named(dialog, "选择程序文件 (.exe)").invoke()
        entries[0].delete(0, tk.END)
        entries[0].insert(0, "wrong.exe")
        button_named(dialog, "添加").invoke()
        self.assertNotIn("wrong.exe", self.config.watchlist)
        entries[0].delete(0, tk.END)
        entries[0].insert(0, "qq.exe")
        before = self.config.watchlist["qq.exe"]
        with patch("ui.manage.DarkDialog", return_value=SimpleNamespace(result=True)) as confirm:
            button_named(dialog, "添加").invoke()
            confirm.assert_called_once()
        after = self.config.watchlist["qq.exe"]
        self.assertEqual(after["display_name"], before["display_name"])
        self.assertEqual(after["enabled"], before["enabled"])
        self.assertEqual(after["is_default"], before["is_default"])
        self.assertEqual(after["exe_path"], "C:/Program Files/QQ/qq.exe")

    def test_failed_setting_rolls_back_checkbox_and_tray_toggle_is_immediate(self):
        page = self.app.settings
        page.variables["show_notifications"].set(False)
        with patch.object(self.config, "set_setting", side_effect=ConfigError("disk-full")):
            page._save_option("show_notifications")
        self.assertTrue(page.variables["show_notifications"].get())
        self.assertIn("disk-full", self.app._feedback)
        with patch.object(self.app.tray, "start") as start, patch.object(self.app.tray, "stop") as stop:
            page.variables["minimize_to_tray"].set(True)
            page._save_option("minimize_to_tray")
            start.assert_called_once()
            page.variables["minimize_to_tray"].set(False)
            page._save_option("minimize_to_tray")
            stop.assert_called_once()

    def test_save_failure_can_cancel_or_explicitly_exit_without_saving(self):
        with patch.object(self.config, "save", side_effect=ConfigError("readonly")), \
             patch("gui.DarkDialog", return_value=SimpleNamespace(result=False)):
            self.assertFalse(self.app._quit_app())
            self.assertTrue(self.root.winfo_exists())
            self.assertTrue(self.monitor.is_running)
        with patch.object(self.config, "save", side_effect=ConfigError("readonly")), \
             patch("gui.DarkDialog", return_value=SimpleNamespace(result=True)):
            self.assertTrue(self.app._quit_app())
            self.assertFalse(self.monitor.is_running)
            self.assertEqual(self.monitor.callbacks, [])

    def test_interval_fast_return_cancels_stale_value_and_preserves_pending_label(self):
        page = self.app.settings
        page._interval_changed(1500)
        page._interval_changed(1000)
        self.wait(240)
        self.assertEqual(self.config.get_setting("poll_interval_ms"), 1000)
        self.assertIsNone(page._interval_job)
        page.interval_scale.set(1700)
        self.wait(35)
        self.assertIsNotNone(page._interval_job)
        page.refresh()
        self.assertEqual(page.interval_label.cget("text"), "1700 ms")
        self.wait(240)
        self.assertEqual(self.config.get_setting("poll_interval_ms"), 1700)
        self.assertIn("1700 ms", self.app.status_label.cget("text"))


if __name__ == "__main__":
    unittest.main()
