"""Pure statistics helpers and the shared, incremental native ranking table."""
import re
import tkinter as tk
from dataclasses import dataclass
from datetime import date, timedelta
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

from ui.theme import COLOR_BG, COLOR_BORDER, COLOR_PRIMARY


@dataclass(frozen=True)
class StatRow:
    process: str
    name: str
    count: int
    running: bool = False


def today_rows(counts, enabled, running):
    """Only enabled applications are included in today's view and summary."""
    return sort_rows([StatRow(proc, name, counts.get(proc, 0), proc in running)
                      for proc, name in enabled.items()], "count", True)


def history_rows(counts, watchlist):
    """Retain historical applications even after their watchlist item is removed."""
    return sort_rows([StatRow(proc, watchlist.get(proc, {}).get("display_name", proc), count)
                      for proc, count in counts.items()], "count", True)


def sort_rows(rows, column, descending):
    """Use numeric count/status keys, with a stable, deterministic name tie-break."""
    rows = sorted(rows, key=lambda row: (row.name.casefold(), row.process))
    key = {"count": lambda row: row.count,
           "rank": lambda row: row.count,
           "display_name": lambda row: row.name.casefold(),
           "process": lambda row: row.process,
           "status": lambda row: row.running}[column]
    return sorted(rows, key=key, reverse=descending)


def validate_range(start, end):
    """Require explicit ISO dates, rather than lexicographically sorting user text."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", start) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", end):
        raise ValueError("请输入完整日期，格式为 YYYY-MM-DD。")
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
    except ValueError:
        raise ValueError("日期不存在，请检查月份与天数。") from None
    if first > last:
        raise ValueError("开始日期不能晚于结束日期。")
    return first.isoformat(), last.isoformat()


def preset_range(days, today=None, history_dates=()):
    end = today or date.today()
    if days < 0:
        valid = []
        for value in history_dates:
            try:
                valid.append(date.fromisoformat(value))
            except ValueError:
                continue
        start = min([end] + valid)
        end = max([end] + valid)
    else:
        start = end - timedelta(days=max(0, days - 1))
    return start.isoformat(), end.isoformat()


class RankingTable(ttk.Frame):
    """A Treeview with retained row identity and proportional, image-drawn bars.

    Bars compare each application with the highest count in the current result.
    Images are transparent outside the track, so native selected rows stay clear.
    """
    def __init__(self, parent, *, status=False, empty_text="暂无使用记录", empty_action=None):
        super().__init__(parent)
        self.show_status = status
        self._rows = []
        self.sort_column = "count"
        self.sort_descending = True
        self._images = {}
        self._image_keys = {}
        self._scale = float(self.tk.call("tk", "scaling")) / (96 / 72)
        self._bar_width = max(28, round(50 * self._scale))
        self._bar_height = max(4, round(6 * self._scale))
        columns = ("rank", "display_name", "process", "count")
        if status:
            columns += ("status",)
        ttk.Style(self).configure("Ranking.Treeview", indent=0)
        self.tree = ttk.Treeview(self, columns=columns, show="tree headings", style="Ranking.Treeview",
                                 selectmode="browse" if status else "extended", height=8)
        self.tree.heading("#0", text="对比", anchor="center")
        # Reserve native tree-item padding as well as the bar and a clear right gap.
        self.tree.column("#0", width=round(84 * self._scale), minwidth=round(84 * self._scale),
                         stretch=False, anchor="w")
        self._headings = {"rank": "#", "display_name": "软件名称", "process": "进程名",
                          "count": "次数", "status": "状态"}
        specifications = (("rank", 30, 26, "center", False),
                          ("display_name", 138, 70, "w", True),
                          ("process", 125, 82, "w", True),
                          ("count", 58, 50, "e", False),
                          ("status", 78, 70, "center", False))
        for column, width, minimum, anchor, stretch in specifications:
            if column not in columns:
                continue
            self.tree.column(column, width=round(width * self._scale),
                             minwidth=round(minimum * self._scale), anchor=anchor, stretch=stretch)
            self.tree.heading(column, anchor=anchor)
            if column != "rank":
                self.tree.heading(column, command=lambda key=column: self.sort_by(key))
        self.tree.tag_configure("alternate", background=COLOR_BG)
        self.tree.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(self, orient=tk.VERTICAL, command=self.tree.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.rowconfigure(0, weight=1)
        self.columnconfigure(0, weight=1)
        self.empty = ttk.Frame(self, style="Card.TFrame", padding=(12, 10))
        self.empty_label = ttk.Label(self.empty, text=empty_text, style="Detail.Card.TLabel",
                                     justify="center", anchor="center")
        self.empty_label.pack()
        if empty_action:
            from ui_motion import MotionButton
            text, command = empty_action
            MotionButton(self.empty, text=text, command=command,
                         style="Primary.TButton").pack(pady=(8, 0))
        self._update_headings()

    def _update_headings(self):
        for column in self.tree["columns"]:
            suffix = (" ▼" if self.sort_descending else " ▲") if column == self.sort_column else ""
            self.tree.heading(column, text=self._headings[column] + suffix)

    def sort_by(self, column):
        # Keep the on-screen selection in view when explicitly reordering.
        # Passive statistics refreshes still preserve the current scroll offset.
        visible_selection = next((item for item in self.tree.selection() if self.tree.bbox(item)), None)
        if column == self.sort_column:
            self.sort_descending = not self.sort_descending
        else:
            self.sort_column = column
            self.sort_descending = column in ("count", "rank", "status")
        self._update_headings()
        self.update_rows(self._rows)
        if visible_selection is not None:
            self.tree.see(visible_selection)

    def _bar(self, count, maximum):
        key = (count, maximum)
        if key not in self._images:
            # Supersampling keeps the small rounded tracks legible at Windows DPI.
            factor = 3
            width, height = self._bar_width * factor, self._bar_height * factor
            image = Image.new("RGBA", (width, height))
            draw = ImageDraw.Draw(image)
            draw.rounded_rectangle((0, 0, width - 1, height - 1), radius=height // 2,
                                   fill=COLOR_BORDER)
            if count and maximum:
                filled = max(1, round(width * count / maximum))
                draw.rounded_rectangle((0, 0, filled - 1, height - 1), radius=min(height // 2, filled // 2),
                                       fill=COLOR_PRIMARY)
            image = image.resize((self._bar_width, self._bar_height), Image.Resampling.LANCZOS)
            self._images[key] = ImageTk.PhotoImage(image, master=self.tree)
        return self._images[key]

    def update_rows(self, rows):
        self._rows = list(rows)
        ordered = sort_rows(self._rows, self.sort_column, self.sort_descending)
        selected, focused, position = self.tree.selection(), self.tree.focus(), self.tree.yview()[0]
        existing = set(self.tree.get_children())
        current = {row.process for row in ordered}
        ranks = {row.process: rank for rank, row in enumerate(sort_rows(self._rows, "count", True), 1)}
        maximum = max((row.count for row in ordered), default=0)
        used_images = set()
        for index, row in enumerate(ordered, 1):
            values = (ranks[row.process], row.name, row.process, row.count)
            if self.show_status:
                values += ("● 运行中" if row.running else "未运行",)
            tags = ("alternate",) if index % 2 == 0 else ()
            key = (row.count, maximum)
            used_images.add(key)
            image = self._bar(*key)
            if row.process in existing:
                if (tuple(map(str, self.tree.item(row.process, "values"))) != tuple(map(str, values))
                        or self.tree.item(row.process, "tags") != tags
                        or self._image_keys.get(row.process) != key):
                    self.tree.item(row.process, values=values, tags=tags, image=image)
                if self.tree.index(row.process) != index - 1:
                    self.tree.move(row.process, "", index - 1)
            else:
                self.tree.insert("", tk.END, iid=row.process, values=values, tags=tags, image=image)
            self._image_keys[row.process] = key
        if existing - current:
            self.tree.delete(*(existing - current))
        self._image_keys = {proc: key for proc, key in self._image_keys.items() if proc in current}
        self._images = {key: image for key, image in self._images.items() if key in used_images}
        retained = tuple(proc for proc in selected if proc in current)
        if retained:
            self.tree.selection_set(retained)
        if focused in current:
            self.tree.focus(focused)
        self.tree.yview_moveto(position)
        if ordered:
            self.empty.place_forget()
        else:
            self.empty.place(relx=.5, rely=.5, anchor="center")
            self.empty.lift()
