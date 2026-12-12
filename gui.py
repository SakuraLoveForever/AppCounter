"""Application composition, main-thread dispatch and desktop lifecycle."""
import os
import queue
import threading
import traceback
import tkinter as tk
from tkinter import ttk

from config import ConfigError
from ui.dialogs import DarkDialog, dark_titlebar
from ui.history import HistoryPage
from ui.manage import ManagePage
from ui.settings import SettingsPage
from ui.theme import COLOR_BG, COLOR_PRIMARY, COLOR_SUCCESS, COLOR_DANGER, COLOR_TEXT_SECONDARY, setup_styles, make_tab_icons
from ui.today import TodayPage
from ui.tray import TrayController
from ui_motion import Motion

APP_TITLE = "AppCounter - 应用使用统计"
APP_ICON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon.ico")


class AppCounterGUI:
    """Compose independent pages; workers publish plain events rather than Tcl calls."""
    def __init__(self, config, monitor):
        self.config, self.monitor = config, monitor
        self._events = queue.SimpleQueue()
        self._closing = False
        self._dirty = True
        self._last_monitor_error = ""
        self._feedback = ""
        self._feedback_error = False
        self._status_state = None
        self.root = tk.Tk()
        self.root.title(APP_TITLE)
        self.root.configure(bg=COLOR_BG)
        scale = float(self.root.tk.call("tk", "scaling")) / (96 / 72)
        self.root.geometry(f"{round(640 * scale)}x{round(420 * scale)}")
        self.root.minsize(round(560 * scale), round(340 * scale))
        self.motion = Motion(self.root, lambda: self.config.get_setting("reduce_motion", False))
        self.root.motion = self.motion
        self.root.report_callback_exception = self._callback_error
        if os.path.exists(APP_ICON):
            self.root.iconbitmap(APP_ICON)
        setup_styles(self.root)
        self.tray = TrayController(self._publish)
        self._build_ui()
        dark_titlebar(self.root)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.bind("<Control-f>", self._focus_search)
        self.root.bind("<MouseWheel>", self._wheel, add="+")
        self.root.bind("<Map>", self._mapped, add="+")
        self.monitor.add_callback(self._on_app_launched)
        if self.config.get_setting("minimize_to_tray", True):
            try:
                self._set_tray(True)
            except ConfigError as error:
                self.report(str(error), error=True)
        self.monitor.start()
        self._update_status_bar()
        self._dispatch_job = self.root.after(80, self._dispatch)
        self._refresh_job = self.root.after(5000, self._periodic_refresh)

    def _build_ui(self):
        status = ttk.Frame(self.root, padding=(10, 5))
        status.pack(side=tk.BOTTOM, fill=tk.X)
        self.status_label = ttk.Label(status, style="Muted.TLabel")
        self.status_label.pack(side=tk.LEFT)
        self.feedback_label = ttk.Label(status, style="Muted.TLabel", anchor="e")
        self.feedback_label.pack(side=tk.RIGHT, fill=tk.X, expand=True, padx=(12, 0))
        ttk.Separator(self.root).pack(side=tk.BOTTOM, fill=tk.X, padx=10)
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=(6, 0))
        self.today = TodayPage(self.notebook, self.config, self.motion,
            on_change=self._data_changed, on_manage=self._open_manage, report=self.report)
        self.history = HistoryPage(self.notebook, self.config, self.motion, report=self.report)
        self.manage = ManagePage(self.notebook, self.config, self.motion,
            on_change=self._watchlist_changed, submit=self._submit, report=self.report)
        self.settings = SettingsPage(self.notebook, self.config, self.motion,
            on_change=self._data_changed, on_tray=self._set_tray, report=self.report)
        self._tab_images = make_tab_icons(self.root)
        for page, text, icon in zip((self.today, self.history, self.manage, self.settings),
                                    ("今日统计", "历史记录", "软件管理", "设置"), self._tab_images):
            self.notebook.add(page, text=" " + text, image=icon, compound=tk.LEFT)
        self.notebook.enable_traversal()
        self.tab_indicator = tk.Frame(self.notebook, bg=COLOR_PRIMARY, height=2)
        self._indicator_bounds = None
        self.notebook.bind("<<NotebookTabChanged>>", self._tab_changed, add="+")
        self.notebook.bind("<Configure>", self._move_tab_indicator, add="+")

    def _publish(self, kind, *payload):
        self._events.put((kind, payload))

    def _submit(self, operation, on_done, on_error):
        def work():
            try:
                result = operation()
            except Exception as error:
                self._publish("task_error", on_error, error)
            else:
                self._publish("task_done", on_done, result)
        threading.Thread(target=work, daemon=True, name="AppCounterDiscovery").start()

    def _on_app_launched(self, proc_name, display_name):
        self._publish("count", display_name)

    def _dispatch(self):
        if self._closing:
            return
        # Collapse a burst of monitoring events into one refresh on the Tk thread.
        latest_name = None
        try:
            for _ in range(200):
                try:
                    kind, payload = self._events.get_nowait()
                except queue.Empty:
                    break
                if kind == "count":
                    self._dirty = True
                    latest_name = payload[0]
                elif kind == "show":
                    self._show_window()
                elif kind == "quit":
                    if self._quit_app():
                        return
                elif kind == "tray_error":
                    self.tray.stop()
                    self._show_window()
                    self.report("系统托盘不可用：" + payload[0], error=True)
                elif kind in ("task_done", "task_error"):
                    callback, result = payload
                    callback(result)
            if latest_name and self.config.get_setting("show_notifications", True):
                self.report(f"已记录：{latest_name}")
            error = getattr(self.monitor, "last_error", "")
            if error != self._last_monitor_error:
                self._last_monitor_error = error
                if error:
                    self.report(error, error=True)
            if self._dirty and self.root.winfo_viewable():
                self._refresh_current()
            self.manage.show_pending_scan()
            self._update_status_bar()
        finally:
            if not self._closing:
                self._dispatch_job = self.root.after(80, self._dispatch)

    def _refresh_current(self):
        if not self.root.winfo_viewable():
            self._dirty = True
            return
        selected = self.root.nametowidget(self.notebook.select())
        selected.refresh()
        self._dirty = False

    def _periodic_refresh(self):
        self._dirty = True
        self._refresh_job = self.root.after(5000, self._periodic_refresh)

    def _data_changed(self):
        self._dirty = True
        self._refresh_current()

    def _watchlist_changed(self):
        self.monitor.refresh_baseline()
        self._data_changed()

    def _tab_changed(self, event=None):
        self._move_tab_indicator()
        self._refresh_current()

    def _move_tab_indicator(self, event=None):
        if not self.notebook.select():
            return
        selected = self.notebook.index("current")
        page = self.root.nametowidget(self.notebook.select())
        y = max(1, page.winfo_y() - 3)
        # Read native tab hit regions; keep ttk's actual DPI/font-dependent geometry.
        xs = [x for x in range(0, self.notebook.winfo_width(), 2)
              if str(self.notebook.tk.call(str(self.notebook), "identify", "tab", x, y)) == str(selected)]
        if not xs:
            return
        target = (xs[0] + 6, xs[-1] - xs[0] - 10)
        start = self._indicator_bounds or target
        self.tab_indicator.place(y=y, height=2)
        self.tab_indicator.lift()

        def place(progress):
            self._indicator_bounds = tuple(a + (b - a) * progress for a, b in zip(start, target))
            self.tab_indicator.place_configure(x=round(self._indicator_bounds[0]),
                width=max(1, round(self._indicator_bounds[1])))

        if start == target:
            self.motion.cancel(self.notebook, "tab")
            place(1)
        else:
            self.motion.animate(self.notebook, "tab", 200, place)

    def report(self, message, error=False):
        self._feedback, self._feedback_error = message, error
        self.feedback_label.configure(text=message, foreground=COLOR_DANGER if error else COLOR_TEXT_SECONDARY)
        self._update_status_bar()

    def _update_status_bar(self):
        running = self.monitor.is_running
        interval = self.config.get_setting('poll_interval_ms', 1000)
        state = (running, interval)
        if state == self._status_state:
            return
        self._status_state = state
        self.status_label.configure(text=f"{'监控运行中' if running else '监控已停止'} · {interval} ms",
            foreground=COLOR_SUCCESS if running else COLOR_DANGER)

    def _callback_error(self, exc_type, error, trace):
        traceback.print_exception(exc_type, error, trace)
        self.report(str(error), error=True)
        if isinstance(error, ConfigError):
            self.settings.refresh()

    def _open_manage(self):
        self.notebook.select(self.manage)
        self.manage.focus_search()

    def _focus_search(self, event=None):
        self._open_manage()
        return "break"

    def _wheel(self, event):
        if event.widget.winfo_toplevel() != self.root:
            return
        selected = self.root.nametowidget(self.notebook.select())
        if selected in (self.manage, self.settings):
            return selected.list.wheel(event)

    def _set_tray(self, enabled):
        if enabled:
            try:
                self.tray.start()
            except (ImportError, OSError) as error:
                raise ConfigError(f"系统托盘不可用：{error}") from error
        else:
            self.tray.stop()

    def _on_close(self):
        if self.config.get_setting("minimize_to_tray", True):
            if self.tray.ready:
                self.root.withdraw()
            else:
                self.report("托盘尚未就绪，窗口已保留；可在设置关闭托盘后退出。", error=True)
        else:
            self._quit_app()

    def _mapped(self, event):
        if event.widget == self.root:
            self._dirty = True

    def _show_window(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()
        self._dirty = True

    def _quit_app(self):
        if self._closing:
            return True
        try:
            self.settings.flush()
            # 确保退出前保存数据
            self.config.save()
        except ConfigError as error:
            self._show_window()
            self.report(str(error), error=True)
            if not DarkDialog(self.root, "无法保存", f"{error}\n\n数据文件保持原状。是否不保存本次更改并退出？", confirm=True).result:
                return False
        self._closing = True
        self.root.after_cancel(self._refresh_job)
        self.root.after_cancel(self._dispatch_job)
        self.motion.finish_all()
        self.monitor.stop()
        self.monitor.remove_callback(self._on_app_launched)
        self.tray.stop()
        self.root.destroy()
        return True

    def run(self):
        """启动 GUI 主循环"""
        self.root.mainloop()
