"""Compact native calendar popup shared by the historical date inputs."""
import calendar
import tkinter as tk
from datetime import date
from tkinter import ttk

from ui.theme import COLOR_BG
from ui.dialogs import dark_titlebar
from ui_motion import MotionButton


class DatePicker:
    def __init__(self, parent, entry):
        self.entry = entry
        self.top = tk.Toplevel(parent, background=COLOR_BG)
        self.top.withdraw()
        self.top.title("选择日期")
        self.top.resizable(False, False)
        self.top.transient(parent.winfo_toplevel())
        self.motion = self.top._root().motion
        self.motion.prepare_fade(self.top)
        try:
            current = date.fromisoformat(entry.get().strip())
        except ValueError:
            current = date.today()
        self._year, self._month = current.year, current.month
        navigation = ttk.Frame(self.top, padding=(5, 5))
        navigation.pack(fill=tk.X)
        self.previous = MotionButton(navigation, text="‹", width=3, command=self._prev_month)
        self.previous.pack(side=tk.LEFT)
        self.lbl_month = ttk.Label(navigation, style="Summary.TLabel")
        self.lbl_month.pack(side=tk.LEFT, expand=True)
        self.next = MotionButton(navigation, text="›", width=3, command=self._next_month)
        self.next.pack(side=tk.RIGHT)
        self._grid_frame = ttk.Frame(self.top, padding=(5, 0, 5, 5))
        self._grid_frame.pack()
        self._draw_grid()
        self.top.update_idletasks()
        x = min(entry.winfo_rootx(), self.top.winfo_screenwidth() - self.top.winfo_reqwidth())
        y = entry.winfo_rooty() + entry.winfo_height() + 2
        if y + self.top.winfo_reqheight() > self.top.winfo_screenheight():
            y = entry.winfo_rooty() - self.top.winfo_reqheight() - 2
        self.top.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.top.deiconify()
        dark_titlebar(self.top)
        self.motion.fade_in(self.top)
        self.top.focus_set()
        self.top.bind("<Escape>", lambda event: self.top.destroy())
        self.top.bind("<FocusOut>", self._on_focus_out)

    def _on_focus_out(self, event):
        self.top.after_idle(self._check_focus)

    def _check_focus(self):
        if not self.top.winfo_exists():
            return
        focused = self.top.focus_get()
        if focused is None or focused.winfo_toplevel() != self.top:
            self.top.destroy()

    def _draw_grid(self):
        for widget in self._grid_frame.winfo_children():
            widget.destroy()
        self.lbl_month.configure(text=f"{self._year} 年 {self._month} 月")
        self.previous.state(["disabled"] if (self._year, self._month) == (1, 1) else ["!disabled"])
        self.next.state(["disabled"] if (self._year, self._month) == (9999, 12) else ["!disabled"])
        for column, weekday in enumerate("一二三四五六日"):
            ttk.Label(self._grid_frame, text=weekday, style="Muted.TLabel", anchor="center").grid(row=0, column=column, sticky="ew")
        today = date.today()
        for row, week in enumerate(calendar.Calendar().monthdayscalendar(self._year, self._month), 1):
            for column, day in enumerate(week):
                if day:
                    is_today = (self._year, self._month, day) == (today.year, today.month, today.day)
                    MotionButton(self._grid_frame, text=str(day), width=3,
                                 style="Primary.TButton" if is_today else "TButton",
                                 command=lambda value=day: self._select(value)).grid(row=row, column=column, padx=1, pady=1)

    def _prev_month(self):
        if (self._year, self._month) == (1, 1):
            return
        if self._month == 1:
            self._year, self._month = self._year - 1, 12
        else:
            self._month -= 1
        self._draw_grid()

    def _next_month(self):
        if (self._year, self._month) == (9999, 12):
            return
        if self._month == 12:
            self._year, self._month = self._year + 1, 1
        else:
            self._month += 1
        self._draw_grid()

    def _select(self, day):
        self.entry.delete(0, tk.END)
        self.entry.insert(0, f"{self._year:04d}-{self._month:02d}-{day:02d}")
        self.entry.focus_set()
        self.top.destroy()
