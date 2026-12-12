"""Today's statistics and actions, independent of the application shell."""
import tkinter as tk
from tkinter import ttk

import windows_apps
from config import ConfigError
from ui.dialogs import DarkDialog
from ui.stats import RankingTable, today_rows
from ui_motion import MotionButton


class TodayPage(ttk.Frame):
    def __init__(self, parent, config, motion, on_change=None, on_manage=None, report=None):
        super().__init__(parent, padding=(0, 8, 0, 0))
        self.manager, self.motion = config, motion
        self.on_change = on_change or self.refresh
        self.on_manage = on_manage or (lambda: None)
        self.report = report or (lambda message, error=False: None)
        self._shown_total = 0
        self._target_total = None
        self._total = 0
        self._running_names = set()
        header = ttk.Frame(self, style="Card.TFrame", padding=(10, 5))
        header.pack(fill=tk.X, pady=(0, 7))
        metrics = ttk.Frame(header, style="Card.TFrame")
        metrics.pack(side=tk.LEFT)
        number = ttk.Frame(metrics, style="Card.TFrame")
        number.pack(anchor="w")
        ttk.Label(number, text="今日切换", style="Detail.Card.TLabel").pack(side=tk.LEFT, padx=(0, 6), anchor="s", pady=4)
        self.total_label = ttk.Label(number, text="0", style="Hero.Card.TLabel")
        self.total_label.pack(side=tk.LEFT)
        ttk.Label(number, text="次", style="Detail.Card.TLabel").pack(side=tk.LEFT, padx=(5, 0), anchor="s", pady=4)
        self.summary_label = ttk.Label(metrics, style="Detail.Card.TLabel")
        self.summary_label.pack(anchor="w")
        actions = ttk.Frame(header, style="Card.TFrame")
        actions.pack(side=tk.RIGHT)
        self.launch_button = MotionButton(actions, text="打开 / 切换", style="Primary.TButton",
                                         command=self.launch_selected)
        self.launch_button.pack(side=tk.LEFT)
        self.launch_button.state(["disabled"])
        MotionButton(actions, text="刷新", style="Subtle.TButton", command=self.refresh).pack(side=tk.LEFT, padx=(4, 0))
        self.reset_button = MotionButton(actions, text="重置今日", style="Danger.TButton", command=self.reset_today)
        self.reset_button.pack(side=tk.LEFT, padx=(4, 0))
        self.table = RankingTable(self, status=True, empty_text="尚未启用监控应用\n添加软件后，切换到它的窗口即可计数。",
                                  empty_action=("去软件管理", self.on_manage))
        self.table.pack(fill=tk.BOTH, expand=True)
        self.tree = self.table.tree
        self.tree.bind("<<TreeviewSelect>>", lambda event: self._selection_changed())
        self.tree.bind("<Return>", lambda event: self.launch_selected())
        self.tree.bind("<Double-1>", self._double_click)

    def _selection_changed(self):
        self.launch_button.state(["!disabled"] if self.tree.selection() else ["disabled"])

    def _double_click(self, event):
        # Use the row under the pointer, never a stale keyboard selection.
        row = self.tree.identify_row(event.y)
        if row and self.tree.identify_region(event.x, event.y) in ("tree", "cell"):
            self.tree.selection_set(row)
            self.tree.focus(row)
            self.launch_selected()
        return "break"

    def refresh(self):
        counts = self.manager.get_today_counts()
        enabled = self.manager.get_enabled_processes()
        if self.winfo_viewable():
            try:
                self._running_names = windows_apps.running_names()
            except OSError as error:
                self.report("读取运行状态失败：" + str(error), error=True)
        rows = today_rows(counts, enabled, self._running_names)
        total = sum(row.count for row in rows)
        self._total = total
        active = sum(row.count > 0 for row in rows)
        self.summary_label.configure(text=f"已使用 {active}/{len(enabled)} 款应用")
        if self._target_total != total:
            self._target_total = total
            previous = self._shown_total

            def show_total(progress):
                self._shown_total = round(previous + (total - previous) * progress)
                self.total_label.configure(text=str(self._shown_total))

            self.motion.animate(self.total_label, "count", 220, show_total)
        self.table.update_rows(rows)
        self.reset_button.state(["!disabled"] if counts else ["disabled"])
        self._selection_changed()

    def launch_selected(self):
        selected = self.tree.selection()
        if not selected:
            return
        proc = selected[0]
        try:
            opened = windows_apps.focus_or_launch(proc, self.manager.get_exe_path(proc))
        except OSError:
            opened = False
        if not opened:
            DarkDialog(self.winfo_toplevel(), "无法打开应用", f"无法打开或切换到 {proc}。\n请在软件管理中手动添加并选择对应程序文件，以关联启动路径。")
            self.report("无法打开或切换到 " + proc, error=True)
        else:
            self.report("已打开或切换到 " + proc)
        self.refresh()

    def reset_today(self):
        if not DarkDialog(self.winfo_toplevel(), "重置今日", "确定要重置今日计数吗？\n历史日期的数据不会受影响，此操作不可撤销。", confirm=True).result:
            return
        try:
            self.manager.reset_today()
        except ConfigError as error:
            self.report(str(error), error=True)
            DarkDialog(self.winfo_toplevel(), "保存失败", str(error))
            return
        self.on_change()
        self.report("今日计数已重置")
