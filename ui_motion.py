"""Small, interruptible Tk transitions; native ttk controls keep their behavior."""
import ctypes
import time
import tkinter as tk
from tkinter import ttk


def system_animations_enabled():
    enabled = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0)
    return bool(enabled.value)


def mix_color(start, end, amount):
    return '#' + ''.join(f'{round(int(start[i:i + 2], 16) * (1 - amount) + int(end[i:i + 2], 16) * amount):02x}'
                         for i in (1, 3, 5))


class Motion:
    def __init__(self, root, reduced):
        self.root = root
        self.reduced = reduced
        self.jobs = {}
        self.free_styles = {}
        self.style_count = 0
        root.bind('<Destroy>', self._destroyed, add='+')
        root.bind('<Unmap>', self._unmapped, add='+')

    @property
    def enabled(self):
        return not self.reduced() and system_animations_enabled()

    def cancel(self, owner, name=None, finish=False):
        for key, (after_id, update) in list(self.jobs.items()):
            if key[0] == owner and (name is None or key[1] == name):
                self.root.after_cancel(after_id)
                del self.jobs[key]
                if finish:
                    update(1.0)

    def finish_all(self):
        for owner, name in list(self.jobs):
            self.cancel(owner, name, finish=True)

    def _destroyed(self, event):
        self.cancel(event.widget)

    def _unmapped(self, event):
        # A withdrawn window or hidden notebook page must not keep drawing.
        if isinstance(event.widget, (tk.Tk, tk.Toplevel)):
            top = event.widget
            for owner, name in list(self.jobs):
                if owner.winfo_toplevel() == top:
                    self.cancel(owner, name, finish=True)
        else:
            self.cancel(event.widget, finish=True)

    def animate(self, owner, name, duration, update):
        self.cancel(owner, name)
        if not getattr(owner, '_motion_destroy_bound', False):
            owner.bind('<Destroy>', self._destroyed, add='+')
            owner._motion_destroy_bound = True
        if not self.enabled:
            self.finish_all()
            update(1.0)
            return
        if not owner.winfo_ismapped():
            update(1.0)
            return
        started = time.perf_counter()
        key = (owner, name)

        def tick():
            self.jobs.pop(key, None)
            if not owner.winfo_exists():
                return
            progress = min(1.0, (time.perf_counter() - started) * 1000 / duration)
            if not self.enabled or not owner.winfo_ismapped():
                progress = 1.0
            update(1 - (1 - progress) ** 3)
            if progress < 1:
                self.jobs[key] = (self.root.after(16, tick), update)

        update(0.0)
        self.jobs[key] = (self.root.after(16, tick), update)

    def prepare_fade(self, window):
        window.attributes('-alpha', .84 if self.enabled else 1.0)

    def fade_in(self, window):
        start = float(window.attributes('-alpha'))
        self.animate(window, 'fade', 160,
                     lambda t: window.attributes('-alpha', start + (1 - start) * t))

    def scroll(self, canvas, delta):
        region = canvas.bbox('all')
        if not region or not delta:
            return 'break'
        total = region[3] - region[1]
        visible = canvas.winfo_height()
        current = canvas.yview()[0] * total
        distance = -delta / 120 * 48
        previous = getattr(canvas, '_scroll_direction', 0)
        pending = (canvas, 'scroll') in self.jobs
        start = canvas._scroll_target if pending and previous * distance > 0 else current
        target = max(0, min(max(0, total - visible), start + distance))
        canvas._scroll_target = target
        canvas._scroll_direction = distance
        self.animate(canvas, 'scroll', 140,
                     lambda t: canvas.yview_moveto((current + (target - current) * t) / max(total, 1)))
        return 'break'


class MotionButton(ttk.Button):
    """A ttk Button with pooled per-widget colors, never a simulated button."""
    def __init__(self, master=None, **kwargs):
        base = kwargs.pop('style', 'TButton')
        super().__init__(master, **kwargs)
        self.motion = self._root().motion
        self._base_style = base
        self._style = ttk.Style(self)
        pool = self.motion.free_styles.setdefault(base, [])
        if pool:
            self._motion_style = pool.pop()
        else:
            self.motion.style_count += 1
            self._motion_style = f'Motion{self.motion.style_count}.{base}'
        self._color = self._style.lookup(base, 'background')
        self._style.configure(self._motion_style, background=self._color)
        self._style.map(self._motion_style, background=[('disabled', self._color), ('!disabled', self._color)])
        self.configure(style=self._motion_style)
        self._paint_after = None
        for event in ('<Enter>', '<Leave>', '<ButtonPress-1>', '<ButtonRelease-1>',
                      '<KeyPress-space>', '<KeyRelease-space>', '<FocusIn>', '<FocusOut>'):
            self.bind(event, self._feedback, add='+')
        self.bind('<Destroy>', self._release_style, add='+')

    def _feedback(self, event):
        # Widget bindings run before ttk class bindings update their state.
        if self._paint_after is None:
            self._paint_after = self.after_idle(self._paint_state)

    def _paint_state(self):
        self._paint_after = None
        if not self.winfo_exists():
            return
        state = self.state()
        target = self._style.lookup(self._base_style, 'background', state)
        start = self._color

        def paint(t):
            self._color = mix_color(start, target, t)
            self._style.configure(self._motion_style, background=self._color)
            self._style.map(self._motion_style, background=[
                ('disabled', self._style.lookup(self._base_style, 'background')),
                ('!disabled', self._color)])

        self.motion.animate(self, 'button', 110, paint)

    def state(self, statespec=None):
        result = super().state(statespec)
        if statespec is not None and hasattr(self, 'motion'):
            self._feedback(None)
        return result

    def _release_style(self, event):
        if event.widget == self:
            if self._paint_after is not None:
                self.after_cancel(self._paint_after)
            self.motion.cancel(self)
            self.motion.free_styles[self._base_style].append(self._motion_style)
