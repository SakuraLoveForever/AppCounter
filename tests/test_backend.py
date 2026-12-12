"""Storage, monitor lifecycle and Windows boundary tests; all writes are isolated."""

import contextlib
import copy
import ctypes
from ctypes import wintypes
from datetime import date
import io
import json
from pathlib import Path
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import config
import main
import monitor
import windows_apps


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "数据.json"
        self.manager = config.ConfigManager(self.path)

    def test_explicit_path_and_independent_defaults_and_snapshots(self):
        original = copy.deepcopy(config.DEFAULT_WATCHLIST)
        self.manager.rename_display("qq.exe", "My QQ")
        other = config.ConfigManager(Path(self.directory.name) / "other.json")
        self.assertEqual(config.DEFAULT_WATCHLIST, original)
        self.assertEqual(other.watchlist["qq.exe"]["display_name"], "QQ")
        self.assertEqual(self.manager.path, str(self.path.resolve()))
        self.manager.watchlist["qq.exe"]["display_name"] = "discarded"
        self.manager.settings["poll_interval_ms"] = 300
        self.manager.counts["2000-01-01"] = {"qq.exe": 99}
        self.assertEqual(self.manager.watchlist["qq.exe"]["display_name"], "My QQ")
        self.assertEqual(self.manager.get_setting("poll_interval_ms"), 1000)
        self.assertEqual(self.manager.counts, {})

    def test_legacy_data_unknown_fields_and_custom_settings_survive(self):
        saved = {"watchlist": {"qq.exe": {"display_name": "保留", "enabled": False,
                                        "is_default": True, "extra": [1, 2]},
                               "custom.exe": {"display_name": "自定义", "enabled": True}},
                 "counts": {"2026-01-01": {"custom.exe": 4}},
                 "settings": {"poll_interval_ms": 300, "future": {"value": 7}},
                 "future_top": ["preserved"]}
        self.path.write_text(json.dumps(saved), encoding="utf-8")
        loaded = config.ConfigManager(self.path)
        self.assertFalse(loaded.watchlist["qq.exe"]["enabled"])
        self.assertEqual(loaded.get_setting("poll_interval_ms"), 300)
        loaded.record_launch("custom.exe")
        reloaded = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(reloaded["future_top"], saved["future_top"])
        self.assertEqual(reloaded["settings"]["future"], {"value": 7})
        self.assertEqual(reloaded["watchlist"]["qq.exe"]["extra"], [1, 2])
        self.assertEqual(reloaded["counts"]["2026-01-01"], {"custom.exe": 4})
        self.assertIn("steam.exe", reloaded["watchlist"])

    def test_atomic_replace_receives_closed_valid_temp_file_in_same_directory(self):
        self.manager.save()
        original = config.os.replace
        replacements = []

        def replace(source, target):
            self.assertEqual(Path(source).parent, self.path.parent)
            # Opening with exclusive access succeeds on Windows only after the writer closes.
            with open(source, "r+", encoding="utf-8") as stream:
                self.assertEqual(json.load(stream)["settings"]["poll_interval_ms"], 300)
            self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["settings"]["poll_interval_ms"], 1000)
            replacements.append((source, target))
            original(source, target)

        with patch("config.os.replace", side_effect=replace):
            self.manager.set_setting("poll_interval_ms", 300)
        self.assertEqual(len(replacements), 1)
        self.assertEqual(list(self.path.parent.glob(".appcounter-*.tmp")), [])

    def test_replace_failure_preserves_old_bytes_and_rolls_back_memory(self):
        self.manager.record_launch("qq.exe")
        original = self.path.read_bytes()
        with patch("config.os.replace", side_effect=PermissionError("locked")):
            with self.assertRaises(config.ConfigError):
                self.manager.reset_all()
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(self.manager.get_today_counts(), {"qq.exe": 1})
        self.assertIn("locked", self.manager.last_error)
        self.assertEqual(list(self.path.parent.glob(".appcounter-*.tmp")), [])
        self.manager.save()
        self.assertEqual(self.manager.last_error, "")

    def test_windows_transient_replace_lock_retries_but_permanent_lock_is_reported(self):
        self.manager.save()
        original = config.os.replace
        locked = PermissionError("sharing lock")
        locked.winerror = 5
        attempts = []

        def replace(source, target):
            attempts.append(source)
            if len(attempts) < 3:
                raise locked
            original(source, target)

        with patch("config.os.replace", side_effect=replace), patch("config.time.sleep") as delay:
            self.manager.set_setting("poll_interval_ms", 300)
        self.assertEqual(len(attempts), 3)
        self.assertEqual(delay.call_count, 2)
        before = self.path.read_bytes()
        with patch("config.os.replace", side_effect=locked) as replacement, patch("config.time.sleep"):
            with self.assertRaises(config.ConfigError):
                self.manager.set_setting("poll_interval_ms", 500)
            self.assertEqual(replacement.call_count, 4)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.manager.get_setting("poll_interval_ms"), 300)

    def test_invalid_or_unreadable_data_is_not_silently_replaced(self):
        for bad in (b"{incomplete", b"[]", b'{"counts": []}',
                    b'{"counts": {"2026-01-01": {"qq.exe": -1}}}',
                    b'{"settings": {"poll_interval_ms": "fast"}}', b"\xff"):
            with self.subTest(bad=bad):
                self.path.write_bytes(bad)
                with self.assertRaises(config.ConfigError):
                    config.ConfigManager(self.path)
                self.assertEqual(self.path.read_bytes(), bad)
        with patch("builtins.open", side_effect=PermissionError("read denied")):
            with self.assertRaises(config.ConfigError):
                config.ConfigManager(self.path)

    def test_custom_duplicate_normalization_crud_and_resets(self):
        before = self.manager.watchlist["qq.exe"]
        self.assertFalse(self.manager.add_custom(" QQ ", "overwrite"))
        self.assertEqual(self.manager.watchlist["qq.exe"], before)
        self.assertTrue(self.manager.add_custom(" MyApp ", "我的应用", "C:/My App/app.exe"))
        self.assertFalse(self.manager.add_custom("myapp.EXE", "duplicate"))
        self.assertEqual(self.manager.get_exe_path("myapp.exe"), "C:/My App/app.exe")
        self.manager.set_exe_path("myapp.exe", "C:/updated.exe")
        self.assertEqual(self.manager.get_exe_path("myapp.exe"), "C:/updated.exe")
        self.manager.rename_display("myapp.exe", "新名称")
        self.assertFalse(self.manager.toggle_enabled("myapp.exe"))
        self.assertNotIn("myapp.exe", self.manager.get_enabled_processes())
        self.manager.record_launch("myapp.exe")
        today = date.today().isoformat()
        self.assertEqual(self.manager.get_range_counts(today, today), {"myapp.exe": 1})
        self.assertEqual(self.manager.get_total_counts(), {"myapp.exe": 1})
        self.assertEqual(self.manager.get_history(1), {today: {"myapp.exe": 1}})
        self.manager.reset_today()
        self.assertEqual(self.manager.counts, {})
        self.manager.remove_custom("qq.exe")
        self.assertIn("qq.exe", self.manager.watchlist)
        self.manager.remove_custom("myapp.exe")
        self.assertNotIn("myapp.exe", self.manager.watchlist)

    def test_concurrent_counts_settings_and_snapshot_reads_do_not_lose_updates(self):
        errors = []

        def count():
            try:
                for _ in range(12):
                    self.manager.record_launch("qq.exe")
                    self.manager.get_today_counts()
                    self.manager.get_range_counts("2000-01-01", "2100-01-01")
            except Exception as error:
                errors.append(error)

        def settings():
            try:
                for interval in (300, 500, 1000):
                    self.manager.set_setting("poll_interval_ms", interval)
                    self.manager.get_all_processes()
            except Exception as error:
                errors.append(error)

        workers = [threading.Thread(target=count) for _ in range(4)] + [threading.Thread(target=settings)]
        for worker in workers:
            worker.start()
        for worker in workers:
            worker.join(10)
            self.assertFalse(worker.is_alive())
        self.assertEqual(errors, [])
        self.assertEqual(self.manager.get_today_counts(), {"qq.exe": 48})
        self.assertEqual(config.ConfigManager(self.path).get_today_counts(), {"qq.exe": 48})

    def test_startup_file_uses_explicit_python_and_utf8_without_touching_real_startup(self):
        startup = Path(self.directory.name) / "Startup" / "AppCounter.bat"
        with patch("config.STARTUP_DIR", str(startup.parent)), patch("config.STARTUP_BAT", str(startup)):
            self.assertTrue(self.manager.enable_startup())
            command = startup.read_text(encoding="utf-8")
            self.assertIn("chcp 65001", command)
            self.assertIn(config.sys.executable, command)
            self.assertIn('main.py" --console', command)
            self.assertTrue(self.manager.get_startup_enabled())
            self.assertTrue(self.manager.disable_startup())
            self.assertFalse(startup.exists())


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.manager = config.ConfigManager(Path(self.directory.name) / "data.json")
        self.engine = monitor.ProcessMonitor(self.manager)
        self.addCleanup(self.engine.stop)

    def test_focus_transitions_no_initial_or_repeated_count_and_disabled_filter(self):
        self.manager.toggle_enabled("qq.exe")
        callback = Mock()
        self.engine.add_callback(callback)
        with patch("monitor.get_foreground_process_name", side_effect=["steam.exe", "steam.exe", "qq.exe", "notepad.exe", "notepad.exe", None, "other.exe", "notepad.exe"]):
            self.engine.refresh_baseline()
            for _ in range(7):
                self.engine._scan()
        self.assertEqual(self.manager.get_today_counts(), {"notepad.exe": 2})
        self.assertEqual(callback.call_count, 2)
        self.engine.remove_callback(callback)
        with patch("monitor.get_foreground_process_name", return_value="steam.exe"):
            self.engine._scan()
        self.assertEqual(callback.call_count, 2)

    def test_long_interval_is_interruptible_and_restarts_do_not_overlap(self):
        self.manager.set_setting("poll_interval_ms", 5000)
        waiting = threading.Event()
        original_wait = self.engine._stop_event.wait

        def wait(seconds):
            waiting.set()
            return original_wait(seconds)

        with patch("monitor.get_foreground_process_name", return_value="steam.exe"), patch.object(self.engine._stop_event, "wait", side_effect=wait):
            for _ in range(3):
                waiting.clear()
                self.engine.start()
                first = self.engine._thread
                self.engine.start()
                self.assertIs(self.engine._thread, first)
                self.assertTrue(waiting.wait(2))
                started = time.monotonic()
                self.engine.stop()
                self.assertLess(time.monotonic() - started, 1.0)
                self.assertFalse(first.is_alive())
                self.assertFalse(self.engine.is_running)
        self.assertEqual(self.manager.counts, {})

    def test_callbacks_may_unregister_themselves_and_stop_monitor(self):
        done = threading.Event()

        def callback(proc, display):
            self.engine.remove_callback(callback)
            self.engine.stop()
            done.set()

        self.engine.add_callback(callback)
        with patch("monitor.get_foreground_process_name", side_effect=["other.exe", "qq.exe"]):
            self.engine.start()
            self.assertTrue(done.wait(2))
            self.engine.stop()
        self.assertEqual(self.manager.get_today_counts(), {"qq.exe": 1})

    def test_storage_failure_has_error_state_and_no_success_callback(self):
        callback = Mock()
        self.engine.add_callback(callback)
        self.engine._stop_event.wait = Mock(return_value=True)
        with patch("monitor.get_foreground_process_name", side_effect=["other.exe", "qq.exe"]), patch("config.os.replace", side_effect=PermissionError("disk locked")), contextlib.redirect_stdout(io.StringIO()):
            self.engine._run_loop()
        callback.assert_not_called()
        self.assertEqual(self.manager.counts, {})
        self.assertIn("disk locked", self.engine.last_error)
        self.assertIn("disk locked", self.manager.last_error)


class WindowsBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.api = Mock()
        self.api.GetWindowTextLengthW.side_effect = lambda hwnd: len(self.titles.get(hwnd, ""))
        self.api.IsWindowVisible.return_value = True
        self.titles = {}
        self.pids = {}

        def write_title(hwnd, buffer, size):
            buffer.value = self.titles[hwnd]
            return len(buffer.value)

        def write_pid(hwnd, pointer):
            pointer._obj.value = self.pids.get(hwnd, 0)
            return 1

        def enumerate_windows(callback, lparam):
            for hwnd in self.titles:
                if not callback(hwnd, lparam):
                    return 0
            return 1

        self.api.GetWindowTextW.side_effect = write_title
        self.api.GetWindowThreadProcessId.side_effect = write_pid
        self.api.EnumWindows.side_effect = enumerate_windows
        self.addCleanup(patch.stopall)
        patch("windows_apps.user32", self.api).start()

    def test_snapshot_is_one_pass_lowercase_and_handles_missing_names(self):
        processes = [SimpleNamespace(info={"name": "QQ.EXE"}), SimpleNamespace(info={"name": None})]
        with patch("windows_apps.psutil.process_iter", return_value=processes) as iterator:
            self.assertEqual(windows_apps.running_names(), {"qq.exe", ""})
            iterator.assert_called_once_with(["name"])

    def test_foreground_no_window_denied_process_and_64_bit_handle(self):
        self.api.GetForegroundWindow.return_value = 0
        self.assertIsNone(windows_apps.get_foreground_process_name())
        hwnd = 0x100000123
        self.api.GetForegroundWindow.return_value = hwnd
        self.pids[hwnd] = 17
        with patch("windows_apps.psutil.Process", return_value=SimpleNamespace(name=lambda: "QQ.EXE")):
            self.assertEqual(windows_apps.get_foreground_process_name(), "qq.exe")
        with patch("windows_apps.psutil.Process", side_effect=windows_apps.psutil.AccessDenied(17)):
            self.assertIsNone(windows_apps.get_foreground_process_name())

    def test_discovery_filters_system_missing_paths_and_keeps_best_title(self):
        self.titles.update({0x100000001: "App", 2: "My Application window", 3: "Explorer", 4: "Denied", 5: "No path"})
        self.pids.update({0x100000001: 1, 2: 1, 3: 2, 4: 3, 5: 4})
        processes = {1: SimpleNamespace(name=lambda: "APP.EXE", exe=lambda: "C:/app.exe"),
                     2: SimpleNamespace(name=lambda: "explorer.exe", exe=lambda: "C:/Windows/explorer.exe"),
                     4: SimpleNamespace(name=lambda: "empty.exe", exe=lambda: "")}

        def process(pid):
            if pid == 3:
                raise windows_apps.psutil.AccessDenied(pid)
            return processes[pid]

        with patch("windows_apps.psutil.Process", side_effect=process):
            self.assertEqual(windows_apps.discover_apps(), {"app.exe": {"display": "My Application window", "path": "C:/app.exe"}})
        self.api.EnumWindows.side_effect = None
        self.api.EnumWindows.return_value = 0
        with self.assertRaises(OSError):
            windows_apps.discover_apps()

    def test_focus_reports_denial_or_missing_window_instead_of_false_success(self):
        with patch("windows_apps.psutil.process_iter", return_value=[SimpleNamespace(info={"name": "APP.EXE", "pid": 12})]):
            self.assertFalse(windows_apps.focus_or_launch("app.exe"))
            self.titles[0x100000001] = "Application"
            self.pids[0x100000001] = 12
            self.api.SetForegroundWindow.return_value = 0
            self.assertFalse(windows_apps.focus_or_launch("app.exe"))
            self.api.SetForegroundWindow.return_value = 1
            self.assertTrue(windows_apps.focus_or_launch("app.exe"))
            self.api.ShowWindow.assert_called_with(0x100000001, 9)

    def test_launch_never_uses_shell_and_reports_process_creation_failure(self):
        with patch("windows_apps.psutil.process_iter", return_value=[]), patch("windows_apps.os.path.isfile", return_value=True), patch("windows_apps.subprocess.Popen") as popen:
            self.assertTrue(windows_apps.focus_or_launch("app.exe", "C:/程序/app.exe"))
            popen.assert_called_once_with(["C:/程序/app.exe"], shell=False)
            popen.side_effect = PermissionError("blocked")
            self.assertFalse(windows_apps.focus_or_launch("app.exe", "C:/程序/app.exe"))

    def test_existing_process_monitor_launch_api_delegates(self):
        with patch("windows_apps.focus_or_launch", return_value=True) as launch:
            self.assertTrue(monitor.ProcessMonitor.focus_or_launch("app.exe", "C:/app.exe"))
            launch.assert_called_once_with("app.exe", "C:/app.exe")


class EntryPointTests(unittest.TestCase):
    def test_reset_failure_reports_error_not_success_without_touching_real_data(self):
        output, error = io.StringIO(), io.StringIO()
        with patch("sys.argv", ["main.py", "--reset"]), patch("main.ConfigManager", side_effect=config.ConfigError("broken data")), contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
            self.assertEqual(main.main(), 1)
        self.assertNotIn("全部历史计数已清除", output.getvalue())
        self.assertIn("broken data", error.getvalue())

    def test_reset_success_only_clears_counts_and_reports_preserved_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.json"
            manager = config.ConfigManager(path)
            manager.rename_display("qq.exe", "保留名称")
            manager.set_setting("poll_interval_ms", 300)
            manager.record_launch("qq.exe")
            expected_watchlist, expected_settings = manager.watchlist, manager.settings
            output = io.StringIO()
            with patch("sys.argv", ["main.py", "--reset"]), patch("main.ConfigManager", return_value=manager), contextlib.redirect_stdout(output):
                self.assertEqual(main.main(), 0)
            reloaded = config.ConfigManager(path)
            self.assertEqual(reloaded.counts, {})
            self.assertEqual(reloaded.watchlist, expected_watchlist)
            self.assertEqual(reloaded.settings, expected_settings)
            self.assertIn("全部历史计数已清除，软件列表与设置已保留", output.getvalue())

    def test_cli_help_describes_foreground_count_and_count_only_reset(self):
        output = io.StringIO()
        with patch("sys.argv", ["main.py", "--help"]), contextlib.redirect_stdout(output):
            with self.assertRaises(SystemExit) as exit_result:
                main.main()
        self.assertEqual(exit_result.exception.code, 0)
        self.assertIn("前台次数", output.getvalue())
        self.assertIn("清除全部历史计数", output.getvalue())
        self.assertIn("保留软件列表与设置", output.getvalue())

    def test_gui_startup_config_failure_shows_native_error_without_opening_gui(self):
        with patch("sys.argv", ["main.py"]), patch("main.run_gui", side_effect=config.ConfigError("broken data")), patch("ctypes.windll.user32.MessageBoxW") as dialog:
            self.assertEqual(main.main(), 1)
            dialog.assert_called_once_with(None, "broken data", "AppCounter 数据错误", 0x10)


if __name__ == "__main__":
    unittest.main()
