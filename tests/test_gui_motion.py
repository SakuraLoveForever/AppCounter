"""Native Tk regression checks, using temporary data and no live monitor."""
import copy
import json
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import config
from gui import AppCounterGUI
from ui.dialogs import DarkDialog
from ui_motion import Motion, MotionButton


class FakeMonitor:
    is_running = False

    def add_callback(self, callback):
        pass

    def remove_callback(self, callback):
        pass

    def start(self):
        self.is_running = True

    def stop(self):
        self.is_running = False

    def refresh_baseline(self):
        pass


class MotionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / 'app_counter_data.json'
        self.file_patch = patch.object(config, 'DATA_FILE', str(self.data))
        self.file_patch.start()
        self.system_patch = patch('ui_motion.system_animations_enabled', return_value=True)
        self.system_patch.start()
        self.config = config.ConfigManager()
        self.config._data['watchlist'] = copy.deepcopy(config.DEFAULT_WATCHLIST)
        self.config.set_setting('minimize_to_tray', False)
        self.app = AppCounterGUI(self.config, FakeMonitor())
        self.root = self.app.root
        self.errors = []
        self.root.report_callback_exception = lambda *args: self.errors.append(args)
        self.wait(260)

    def tearDown(self):
        if self.root.winfo_exists():
            self.app._quit_app()
        self.system_patch.stop()
        self.file_patch.stop()
        self.tmp.cleanup()
        self.assertEqual(self.errors, [])

    def wait(self, ms=280):
        self.root.after(ms, self.root.quit)
        self.root.mainloop()

    def wait_until(self, predicate, timeout_ms=1500):
        deadline = time.perf_counter() + timeout_ms / 1000

        def check():
            if predicate() or time.perf_counter() >= deadline:
                self.root.quit()
            else:
                self.root.after(2, check)

        self.root.after(0, check)
        self.root.mainloop()
        self.assertTrue(predicate(), 'Timed out waiting for observable Tk state')

    def test_motion_retarget_destroy_and_reduced(self):
        values = []
        owner = tk.Frame(self.root)
        owner.pack()
        self.wait(230)
        self.app.motion.animate(owner, 'probe', 100, values.append)
        self.wait(30)
        self.app.motion.animate(owner, 'probe', 60, lambda t: values.append(10 + t))
        self.wait(100)
        self.assertEqual(values[-1], 11)
        self.assertFalse(self.app.motion.jobs)

        self.app.motion.animate(owner, 'probe', 100, values.append)
        owner.destroy()
        self.wait(130)
        self.assertFalse(self.app.motion.jobs)
        self.app.settings.variables["reduce_motion"].set(True)
        self.app.settings._save_option("reduce_motion")
        self.app.motion.animate(self.root, 'instant', 100, values.append)
        self.assertEqual(values[-1], 1)
        self.assertFalse(self.app.motion.jobs)
        self.assertTrue(json.loads(self.data.read_text(encoding='utf-8'))['settings']['reduce_motion'])

    def test_system_reduction_and_empty_data(self):
        with patch('ui_motion.system_animations_enabled', return_value=False):
            values = []
            self.app.motion.animate(self.root, 'system', 100, values.append)
            self.assertEqual(values, [1])
            self.assertFalse(self.app.motion.jobs)
        for proc in list(self.config.get_enabled_processes()):
            self.config.toggle_enabled(proc)
        self.app.today.refresh()
        self.wait()
        self.assertEqual(self.app.today.tree.get_children(), ())
        self.assertIn('0/0', self.app.today.summary_label.cget('text'))

    def test_incremental_refresh_snapshot_and_row_retention(self):
        self.app.settings.variables["reduce_motion"].set(True)
        self.app.settings._save_option("reduce_motion")
        tree = self.app.today.tree
        selected = tree.get_children()[2]
        focused = tree.get_children()[1]
        tree.selection_set(selected)
        tree.focus(focused)
        tree.yview_moveto(.4)
        position = tree.yview()[0]
        with patch('psutil.process_iter', return_value=[SimpleNamespace(info={'name': 'QQ.EXE'}), SimpleNamespace(info={'name': None})]) as iterator, patch.object(tree, 'delete', wraps=tree.delete) as delete, patch.object(tree, 'insert', wraps=tree.insert) as insert:
            self.app.today.refresh()
            iterator.assert_called_once_with(['name'])
            delete.assert_not_called()
            insert.assert_not_called()
        self.assertEqual(tree.selection(), (selected,))
        self.assertEqual(tree.focus(), focused)
        self.assertAlmostEqual(tree.yview()[0], position)
        self.assertIn('运行中', tree.item('qq.exe', 'values')[-1])
        self.config.toggle_enabled(selected)
        self.app.today.refresh()
        self.assertFalse(tree.exists(selected))

    def test_count_tween_latest_target_and_hidden(self):
        self.config.record_launch('qq.exe')
        self.app.today.refresh()
        self.wait(40)
        self.config.record_launch('qq.exe')
        self.app.today.refresh()
        self.wait()
        self.assertEqual('2', self.app.today.total_label.cget('text'))
        self.root.withdraw()
        self.config.record_launch('qq.exe')
        self.app.today.refresh()
        self.assertEqual('3', self.app.today.total_label.cget('text'))
        self.assertFalse(self.app.motion.jobs)

    def test_notebook_keyboard_indicator_and_minimum_layout(self):
        self.app.notebook.focus_force()
        self.app.notebook.event_generate('<Control-Tab>')
        self.wait()
        self.assertEqual(self.app.notebook.index('current'), 1)
        for index in [2, 0, 3, 1, 3]:
            self.app.notebook.select(index)
            self.wait(15)
        self.wait()
        self.assertEqual(self.app.notebook.index('current'), 3)
        self.assertTrue(self.app.tab_indicator.winfo_ismapped())
        self.assertFalse(self.app.motion.jobs)
        width, height = self.root.minsize()
        self.root.geometry(f'{width}x{height}')
        self.wait_until(lambda: self.root.winfo_width() == width and self.root.winfo_height() == height
                        and self.app.notebook.winfo_width() == self.root.winfo_width() - 20
                        and all(child.winfo_y() + child.winfo_height() <= self.app.settings.winfo_height() + 1
                                for child in self.app.settings.winfo_children()))
        for child in self.app.settings.winfo_children():
            self.assertLessEqual(child.winfo_y() + child.winfo_height(), self.app.settings.winfo_height() + 1)

    def test_rapid_tab_return_before_first_frame_cancels_previous_target(self):
        self.app.notebook.select(0)
        self.root.update_idletasks()
        self.app._move_tab_indicator()
        self.app.motion.finish_all()
        original = self.app._indicator_bounds
        self.app.notebook.select(1)
        self.root.update_idletasks()
        self.app._move_tab_indicator()
        self.assertIn((self.app.notebook, 'tab'), self.app.motion.jobs)
        self.assertEqual(self.app._indicator_bounds, original)
        self.app.notebook.select(0)
        self.root.update_idletasks()
        self.app._move_tab_indicator()
        self.wait_until(lambda: (self.app.notebook, 'tab') not in self.app.motion.jobs)
        self.assertEqual(self.app.notebook.index('current'), 0)
        self.assertEqual(self.app._indicator_bounds, original)
        self.assertEqual(self.app.tab_indicator.winfo_x(), round(original[0]))

    def test_buttons_native_command_focus_and_disabled(self):
        calls = []
        button = MotionButton(self.app.today, text='probe', command=lambda: calls.append(1))
        button.pack()
        self.wait_until(button.winfo_ismapped)
        base = button._style.lookup(button._base_style, 'background')
        button.event_generate('<Leave>')
        self.wait_until(lambda: button._color == base and (button, 'button') not in self.app.motion.jobs)
        target = button._style.lookup(button._base_style, 'background', ('active',))
        # Keep real Tk scheduling/state/painting, but pin animation progress so a
        # busy Windows message loop cannot skip the interpolation being tested.
        clock = SimpleNamespace(now=0.0)
        with patch('ui_motion.time', SimpleNamespace(perf_counter=lambda: clock.now)):
            button.event_generate('<Enter>')
            self.wait_until(lambda: (button, 'button') in self.app.motion.jobs)
            clock.now = .055
            self.wait_until(lambda: button._color not in (base, target))
            self.assertNotEqual(button._color, base)
            self.assertNotEqual(button._color, target)
            self.assertEqual(button._style.lookup(button._motion_style, 'background', ('active',)), button._color)
            clock.now = .110
            self.wait_until(lambda: (button, 'button') not in self.app.motion.jobs)
            self.assertEqual(button._color, target)
        button.event_generate('<Leave>')
        self.wait()
        button.focus_force()
        button.event_generate('<KeyPress-space>')
        button.event_generate('<KeyRelease-space>')
        self.wait(130)
        self.assertEqual(calls, [1])
        button.state(['disabled'])
        button.invoke()
        self.assertEqual(calls, [1])
        button.destroy()

    def test_nested_error_dialog_grab_and_early_close(self):
        self.app.manage.add_custom()
        self.wait(30)
        parent = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))

        def close_error():
            child = next(w for w in parent.winfo_children() if isinstance(w, tk.Toplevel))
            child.event_generate('<Escape>')

        self.root.after(45, close_error)
        DarkDialog(parent, '输入提示', '请输入进程名称。')
        self.assertEqual(parent.grab_current(), parent)
        parent.destroy()
        self.app.motion.finish_all()
        self.wait()
        self.assertFalse(self.app.motion.jobs)

    def test_scroll_reversal_empty_and_modal_close(self):
        self.app.notebook.select(self.app.manage)
        self.wait(30)
        canvas = self.app.manage.list.canvas
        self.app.motion.scroll(canvas, -120)
        self.wait(30)
        self.assertGreater(canvas.yview()[0], 0)
        self.app.motion.scroll(canvas, 120)
        self.wait()
        self.assertLessEqual(canvas.yview()[0], .02)
        self.app.manage.search_var.set('no-match-fixture')
        self.wait(30)
        self.assertEqual(len(self.app.manage.list.content.winfo_children()), 1)
        self.app.manage.add_custom()
        self.wait(30)
        dialog = next(w for w in self.root.winfo_children() if isinstance(w, tk.Toplevel))
        self.assertEqual(dialog.grab_current(), dialog)
        self.assertGreaterEqual(float(dialog.attributes('-alpha')), .84)
        self.assertLess(float(dialog.attributes('-alpha')), 1)
        dialog.event_generate('<Escape>')
        self.wait()
        self.assertFalse(dialog.winfo_exists())
        self.assertFalse(self.app.motion.jobs)


if __name__ == '__main__':
    unittest.main()
