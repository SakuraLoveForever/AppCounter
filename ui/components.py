"""Small shared native widgets; no application lifecycle or storage concerns."""
import tkinter as tk
from tkinter import ttk

from ui.theme import COLOR_BG


class ScrollingList(ttk.Frame):
    def __init__(self, parent, motion):
        super().__init__(parent)
        self.motion = motion
        self._reveal_job = None
        self._pending_reveal = None
        self._content_size = None
        self.canvas = tk.Canvas(self, bg=COLOR_BG, highlightthickness=0, width=0, height=0,
                                yscrollincrement=1, takefocus=False)
        self.content = ttk.Frame(self.canvas)
        self._window = self.canvas.create_window((0, 0), window=self.content, anchor="nw")
        self.scrollbar = ttk.Scrollbar(self, orient=tk.VERTICAL, command=self._scroll_direct)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.content.bind("<Configure>", self._content_changed)
        self.canvas.bind("<Configure>", self._resized)
        self.bind("<Destroy>", self._destroyed, add="+")

    def _content_changed(self, event):
        size = (event.width, event.height)
        if size != self._content_size:
            self._content_size = size
            self.canvas.configure(scrollregion=self.canvas.bbox(self._window))
            self._reveal_focused()

    def _resized(self, event):
        self.canvas.itemconfigure(self._window, width=event.width)
        self._reveal_focused()

    def _reveal_focused(self):
        focused = self.focus_get()
        if focused is not None and str(focused).startswith(str(self.content) + "."):
            self.reveal(focused)

    def _destroyed(self, event):
        if event.widget == self:
            self._cancel_reveal()

    def _cancel_reveal(self):
        if self._reveal_job is not None:
            self.after_cancel(self._reveal_job)
            self._reveal_job = None
        self._pending_reveal = None

    def _scroll_direct(self, *args):
        self._cancel_reveal()
        self.motion.cancel(self.canvas, "scroll")
        self.canvas.yview(*args)

    def wheel(self, event):
        self._cancel_reveal()
        return self.motion.scroll(self.canvas, event.delta)

    def reveal(self, widget):
        """Keep keyboard-focused row actions in view without stealing focus."""
        self._pending_reveal = widget
        if self._reveal_job is None:
            self._reveal_job = self.after_idle(self._reveal_pending)

    def _reveal_pending(self):
        self._reveal_job = None
        widget = self._pending_reveal
        self._pending_reveal = None
        if widget is None or not widget.winfo_exists() or not self.canvas.winfo_ismapped():
            return
        self.motion.cancel(self.canvas, "scroll")
        total = max(1, self.content.winfo_height())
        # Use Tk's content coordinates, not Win32 screen positions that may still
        # describe the previous frame while a resize/Canvas relocation settles.
        y, current = 0, widget
        while current != self.content:
            y += current.winfo_y()
            current = current.master
        top = self.canvas.canvasy(0)
        bottom = top + self.canvas.winfo_height()
        if y < top:
            self.canvas.yview_moveto(y / total)
        elif y + widget.winfo_height() > bottom:
            self.canvas.yview_moveto((y + widget.winfo_height() - self.canvas.winfo_height()) / total)
