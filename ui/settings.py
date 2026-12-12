"""Settings, data actions and truthful persistence feedback."""
import tkinter as tk
from tkinter import ttk

from config import ConfigError
from ui.components import ScrollingList
from ui.dialogs import DarkDialog
from ui.theme import COLOR_BG, COLOR_BUTTON, COLOR_HOVER, COLOR_PRIMARY, COLOR_CARD_BG
from ui_motion import MotionButton


class SettingsPage(ttk.Frame):
    def __init__(self, parent, config, motion, on_change, on_tray, report):
        super().__init__(parent, padding=(0, 8, 0, 0))
        self.manager, self.motion = config, motion
        self.on_change, self.on_tray, self.report = on_change, on_tray, report
        self.list = ScrollingList(self, motion)
        self.list.pack(fill=tk.BOTH, expand=True)
        self.variables = {}
        card = self._card("常规行为")
        for key, title in (
            ("minimize_to_tray", "关闭窗口时最小化到系统托盘"),
            ("start_with_windows", "开机时在后台启动监控"),
            ("show_notifications", "在状态栏显示应用切换提示"),
            ("reduce_motion", "减少动态效果（同时遵循系统设置）"),
        ):
            variable = tk.BooleanVar()
            self.variables[key] = variable
            control = ttk.Checkbutton(card, text=title, variable=variable, style="Card.TCheckbutton",
                                      command=lambda k=key: self._save_option(k))
            control.pack(fill=tk.X, pady=2)
            control.bind("<FocusIn>", lambda event: self.list.reveal(event.widget), add="+")
        interval = self._card("检测频率")
        self.interval_label = ttk.Label(interval, style="Summary.Card.TLabel", width=9, anchor="e")
        self.interval_label.pack(side=tk.RIGHT, padx=(8, 0))
        ttk.Label(interval, text="100 ms – 5 s", style="Detail.Card.TLabel").pack(side=tk.LEFT, padx=(0, 8))
        self._initializing = True
        self._interval_job = None
        self.interval_scale = tk.Scale(interval, from_=100, to=5000, resolution=100,
            showvalue=False, orient=tk.HORIZONTAL, bg=COLOR_BUTTON, activebackground=COLOR_HOVER,
            troughcolor=COLOR_BG, highlightbackground=COLOR_CARD_BG, highlightcolor=COLOR_PRIMARY,
            highlightthickness=1, borderwidth=0, sliderrelief="flat", width=12,
            command=self._interval_changed)
        self.interval_scale.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.interval_scale.bind("<FocusIn>", lambda event: self.list.reveal(event.widget), add="+")
        data = self._card("本地数据")
        row = ttk.Frame(data, style="Card.TFrame")
        row.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(row, text="文件", style="Detail.Card.TLabel").pack(side=tk.LEFT, padx=(0, 8))
        self.data_path = ttk.Entry(row, width=20)
        self.data_path.insert(0, self.manager.path)
        self.data_path.state(["readonly"])
        self.data_path.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.data_path.bind("<FocusIn>", lambda event: self.list.reveal(event.widget), add="+")
        actions = ttk.Frame(data, style="Card.TFrame")
        actions.pack(fill=tk.X)
        for text, command, style in (("清除今日", self.reset_today, "TButton"),
                                     ("清除全部历史", self.reset_all, "Danger.TButton")):
            control = MotionButton(actions, text=text, command=command, style=style)
            control.pack(side=tk.LEFT, padx=(0, 4))
            control.bind("<FocusIn>", lambda event: self.list.reveal(event.widget), add="+")
        self.refresh()
        self.after_idle(self._finish_initializing)

    def _card(self, title):
        outer = ttk.Frame(self.list.content, style="Card.TFrame", padding=(9, 6))
        outer.pack(fill=tk.X, pady=(0, 6))
        header = ttk.Frame(outer, style="Card.TFrame")
        header.pack(fill=tk.X, pady=(0, 4))
        ttk.Label(header, text=title, style="Summary.Card.TLabel").pack(side=tk.LEFT)
        body = ttk.Frame(outer, style="Card.TFrame")
        body.pack(fill=tk.X)
        return body

    def _finish_initializing(self):
        self._initializing = False

    def refresh(self):
        for key, variable in self.variables.items():
            value = self.manager.get_startup_enabled() if key == "start_with_windows" else self.manager.get_setting(key, False)
            variable.set(value)
        interval = int(self.interval_scale.get()) if self._interval_job is not None else self.manager.get_setting("poll_interval_ms", 1000)
        self.interval_label.config(text=f"{interval} ms")
        if self._interval_job is None:
            self.interval_scale.set(interval)

    def _save_option(self, key):
        value = self.variables[key].get()
        previous = self.manager.get_setting(key, False)
        try:
            if key == "start_with_windows":
                success = self.manager.enable_startup() if value else self.manager.disable_startup()
                if not success:
                    raise ConfigError("无法更新开机自启，请检查启动文件夹权限。")
            else:
                self.manager.set_setting(key, value)
                if key == "minimize_to_tray":
                    try:
                        self.on_tray(value)
                    except (ConfigError, OSError):
                        self.manager.set_setting(key, previous)
                        raise
                elif key == "reduce_motion":
                    self.motion.finish_all()
        except (ConfigError, OSError) as error:
            self.refresh()
            self.report(str(error), error=True)
            return
        self.refresh()
        self.report("设置已保存")

    def _interval_changed(self, value):
        value = int(float(value))
        self.interval_label.config(text=f"{value} ms")
        if self._interval_job is not None:
            self.after_cancel(self._interval_job)
            self._interval_job = None
        if self._initializing or value == self.manager.get_setting("poll_interval_ms", 1000):
            return
        self._interval_job = self.after(180, lambda: self._save_interval(value))

    def _save_interval(self, value):
        self._interval_job = None
        try:
            self.manager.set_setting("poll_interval_ms", value)
        except ConfigError as error:
            self.refresh()
            self.report(str(error), error=True)
            return
        self.report(f"检测间隔已更新为 {value} ms")

    def flush(self):
        if self._interval_job is not None:
            self.after_cancel(self._interval_job)
            self._interval_job = None
            self.manager.set_setting("poll_interval_ms", int(self.interval_scale.get()))

    def reset_today(self):
        self._reset("清除今日", "确定清除今日计数吗？\n此操作不可撤销。", self.manager.reset_today)

    def reset_all(self):
        self._reset("清除全部历史", "确定清除全部历史计数吗？\n此操作不可撤销，监控列表和设置会保留。", self.manager.reset_all)

    def _reset(self, title, message, operation):
        if not DarkDialog(self.winfo_toplevel(), title, message, confirm=True).result:
            return
        try:
            operation()
        except ConfigError as error:
            self.report(str(error), error=True)
            return
        self.on_change()
        self.report("数据已清除")
