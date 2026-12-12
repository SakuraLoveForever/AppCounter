"""Committed date queries, validation, presets and historical rankings."""
import tkinter as tk
from tkinter import ttk

from ui.date_picker import DatePicker
from ui.stats import RankingTable, history_rows, preset_range, validate_range
from ui.theme import COLOR_DANGER
from ui_motion import MotionButton


class HistoryPage(ttk.Frame):
    def __init__(self, parent, config, motion, report=None):
        super().__init__(parent, padding=(0, 8, 0, 0))
        self.manager, self.motion = config, motion
        self.report = report or (lambda message, error=False: None)
        self._committed_range = None
        self._writing_dates = False
        self.preset_var = tk.IntVar(self, -99)
        dates = ttk.Frame(self)
        dates.pack(fill=tk.X)
        self.date_vars = [tk.StringVar(self), tk.StringVar(self)]
        entries = []
        for label, variable in zip(("从", "到"), self.date_vars):
            ttk.Label(dates, text=label, style="Muted.TLabel").pack(side=tk.LEFT, padx=(0, 4))
            entry = ttk.Entry(dates, textvariable=variable, width=11)
            entry.pack(side=tk.LEFT)
            entry.bind("<Return>", lambda event: self.query())
            MotionButton(dates, text="日历", style="Subtle.TButton", command=lambda target=entry: DatePicker(self, target)).pack(side=tk.LEFT, padx=(3, 7))
            variable.trace_add("write", self._date_edited)
            entries.append(entry)
        self.entry_start, self.entry_end = entries
        self.query_button = MotionButton(dates, text="查询", style="Primary.TButton", command=self.query)
        self.query_button.pack(side=tk.RIGHT)
        self.error_label = ttk.Label(self, text="", foreground=COLOR_DANGER, style="Muted.TLabel")
        presets = ttk.Frame(self)
        presets.pack(fill=tk.X, pady=(7, 7))
        for label, days in (("今天", 0), ("近3天", 3), ("近7天", 7), ("近30天", 30), ("全部", -1)):
            ttk.Radiobutton(presets, text=label, value=days, variable=self.preset_var,
                            style="Preset.TRadiobutton", command=lambda count=days: self.quick_query(count)).pack(side=tk.LEFT, padx=(0, 3))
        self.summary_label = ttk.Label(presets, style="Summary.TLabel")
        self.summary_label.pack(side=tk.RIGHT)
        self.table = RankingTable(self, empty_text="此日期范围暂无使用记录\n尝试其他日期，或继续使用已监控的应用。")
        self.table.pack(fill=tk.BOTH, expand=True)
        self.tree = self.table.tree
        start, end = preset_range(7)
        self._writing_dates = True
        self.date_vars[0].set(start)
        self.date_vars[1].set(end)
        self._writing_dates = False
        self._committed_range = (start, end)
        self.preset_var.set(7)

    def _date_edited(self, *args):
        if not self._writing_dates:
            self.preset_var.set(-99)
            self._clear_error()

    def _clear_error(self):
        self.error_label.pack_forget()
        for entry in (self.entry_start, self.entry_end):
            entry.state(["!invalid"])

    def quick_query(self, days):
        start, end = preset_range(days, history_dates=self.manager.counts if days < 0 else ())
        self._writing_dates = True
        try:
            self.date_vars[0].set(start)
            self.date_vars[1].set(end)
        finally:
            self._writing_dates = False
        self.preset_var.set(days)
        return self.query()

    def query(self):
        try:
            selected_range = validate_range(self.entry_start.get().strip(), self.entry_end.get().strip())
        except ValueError as error:
            self.error_label.configure(text=str(error))
            # Reserve a real layout row only on failure; it never covers results.
            self.error_label.pack(fill=tk.X, before=self.table, pady=(0, 5))
            for entry in (self.entry_start, self.entry_end):
                entry.state(["invalid"])
            self.report(str(error), error=True)
            return False
        self._clear_error()
        self._committed_range = selected_range
        self.refresh()
        return True

    def refresh(self):
        """Refresh the committed query without rewriting a user's unfinished input."""
        if self._committed_range is None:
            return
        preset = self.preset_var.get()
        if preset != -99:
            current = preset_range(preset, history_dates=self.manager.counts if preset < 0 else ())
            if current != self._committed_range:
                self._committed_range = current
                self._writing_dates = True
                try:
                    for variable, value in zip(self.date_vars, current):
                        variable.set(value)
                finally:
                    self._writing_dates = False
        counts = self.manager.get_range_counts(*self._committed_range)
        rows = history_rows(counts, self.manager.watchlist)
        self.summary_label.configure(text=f"{sum(counts.values())} 次 · {len(counts)} 款")
        self.table.update_rows(rows)
