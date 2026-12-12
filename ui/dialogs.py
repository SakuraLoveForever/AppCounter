"""Consistent native modal prompts, focus restoration and lightweight transitions."""
import tkinter as tk
from tkinter import ttk, simpledialog

from ui.theme import COLOR_BG
from ui_motion import MotionButton


def dark_titlebar(window):
    """在支持的 Windows 版本上设置深色标题栏。"""
    import ctypes
    from ctypes import wintypes

    window.update_idletasks()
    hwnd = wintypes.HWND(int(window.tk.call("wm", "frame", str(window)), 16))
    enabled = wintypes.BOOL(True)
    try:
        set_attribute = ctypes.windll.dwmapi.DwmSetWindowAttribute
        if set_attribute(hwnd, 20, ctypes.byref(enabled), ctypes.sizeof(enabled)) != 0:
            set_attribute(hwnd, 19, ctypes.byref(enabled), ctypes.sizeof(enabled))
    except (AttributeError, OSError):
        pass


class DarkDialog(simpledialog.Dialog):
    """应用内提示、确认和重命名，共用 Tk 的模态窗口行为。"""

    def __init__(self, parent, title, message, *, confirm=False, initial=None):
        self.message = message
        self.confirm = confirm
        self.initial = initial
        previous_grab = parent.grab_current()
        try:
            super().__init__(parent, title)
        finally:
            if previous_grab is not None and previous_grab.winfo_exists():
                previous_grab.grab_set()

    def body(self, master):
        self.configure(bg=COLOR_BG)
        master.configure(bg=COLOR_BG, padx=14, pady=10)
        self.resizable(False, False)
        self._root().motion.prepare_fade(self)
        self.bind("<Map>", self._mapped)
        ttk.Label(master, text=self.message, wraplength=350, justify="left").pack(anchor="w")
        if self.initial is not None:
            self.entry = ttk.Entry(master, width=32)
            self.entry.insert(0, self.initial)
            self.entry.selection_range(0, tk.END)
            self.entry.pack(fill=tk.X, pady=(8, 0))
            return self.entry

    def _mapped(self, event):
        if event.widget == self:
            dark_titlebar(self)
            self._root().motion.fade_in(self)

    def buttonbox(self):
        actions = ttk.Frame(self)
        actions.pack(fill=tk.X, padx=19, pady=(0, 14))
        ok = MotionButton(actions, text="确定", command=self.ok,
                          style="Danger.TButton" if self.confirm else "Primary.TButton")
        ok.pack(side=tk.RIGHT)
        ok.bind("<Return>", self.ok)
        if self.confirm or self.initial is not None:
            cancel = MotionButton(actions, text="取消", command=self.cancel)
            cancel.pack(side=tk.RIGHT, padx=(0, 5))
            cancel.bind("<Return>", self.cancel)
            if self.confirm:
                self.initial_focus = cancel
        else:
            self.initial_focus = ok
        if self.initial is not None:
            self.entry.bind("<Return>", self.ok)
        self.bind("<Escape>", self.cancel)

    def apply(self):
        self.result = self.entry.get() if self.initial is not None else True


def new_dialog(parent, title):
    dialog = tk.Toplevel(parent, bg=COLOR_BG)
    dialog.withdraw()
    parent._root().motion.prepare_fade(dialog)
    dialog.title(title)
    dialog.transient(parent)
    dialog.resizable(False, False)
    dialog.bind("<Escape>", lambda event: dialog.destroy())
    return dialog


def show_dialog(dialog, parent):
    dialog.update_idletasks()
    x = parent.winfo_rootx() + (parent.winfo_width() - dialog.winfo_reqwidth()) // 2
    y = parent.winfo_rooty() + (parent.winfo_height() - dialog.winfo_reqheight()) // 2
    dialog.geometry(f"+{max(0, x)}+{max(0, y)}")
    dialog.deiconify()
    dark_titlebar(dialog)
    dialog.grab_set()
    dialog.focus_set()
    parent._root().motion.fade_in(dialog)
