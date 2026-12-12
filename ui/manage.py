"""Watchlist management and asynchronous visible-window discovery."""
import os
import tkinter as tk
from tkinter import ttk, filedialog

import windows_apps
from config import ConfigError
from ui.components import ScrollingList
from ui.dialogs import DarkDialog, new_dialog, show_dialog
from ui.theme import COLOR_CARD_BG
from ui_motion import MotionButton


class ManagePage(ttk.Frame):
    def __init__(self, parent, config, motion, on_change, submit, report):
        super().__init__(parent, padding=(0, 8, 0, 0))
        self.manager, self.motion = config, motion
        self.on_change, self.submit, self.report = on_change, submit, report
        self._items = None
        self._scanning = False
        self._pending_scan = None
        self._last_query = None
        self._action_buttons = {}
        controls = ttk.Frame(self)
        controls.pack(fill=tk.X, pady=(0, 6))
        ttk.Label(controls, text="软件管理", style="Summary.TLabel").pack(side=tk.LEFT)
        self.result_label = ttk.Label(controls, style="Muted.TLabel")
        self.result_label.pack(side=tk.LEFT, padx=(8, 0))
        self.scan_button = MotionButton(controls, text="扫描运行中应用", style="Primary.TButton", command=self.scan)
        self.scan_button.pack(side=tk.RIGHT)
        MotionButton(controls, text="手动添加", command=self.add_custom).pack(side=tk.RIGHT, padx=(0, 4))
        search = ttk.Frame(self)
        search.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(search, text="搜索名称 / 进程", style="Muted.TLabel").pack(side=tk.LEFT, padx=(0, 8))
        self.search_var = tk.StringVar()
        self.search_entry = ttk.Entry(search, textvariable=self.search_var)
        self.search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.clear_button = MotionButton(search, text="清除", style="Subtle.TButton", command=lambda: self.search_var.set(""))
        self.clear_button.pack(side=tk.LEFT, padx=(4, 0))
        self.search_entry.bind("<Escape>", lambda event: self.search_var.set(""))
        self.search_var.trace_add("write", lambda *args: self._filter())
        self.list = ScrollingList(self, motion)
        self.list.pack(fill=tk.BOTH, expand=True)

    def focus_search(self):
        self.search_entry.focus_set()
        self.search_entry.selection_range(0, tk.END)

    def refresh(self):
        items = self.manager.get_all_processes()
        if items != self._items:
            self._items = items
            self._filter()

    def _filter(self):
        query = self.search_var.get().strip().lower()
        position = self.list.canvas.yview()[0] if self._last_query == query else 0
        focus_key = getattr(self.focus_get(), "_manage_key", None)
        self._last_query = query
        self.clear_button.state(["!disabled"] if self.search_var.get() else ["disabled"])
        items = [item for item in (self._items or [])
                 if query in item["display_name"].lower() or query in item["process"].lower()]
        self.result_label.config(text=f"{len(items)} / {len(self._items or [])} 款")
        self.motion.cancel(self.list.canvas, "scroll")
        for widget in self.list.content.winfo_children():
            widget.destroy()
        self._action_buttons = {}
        for item in items:
            self._create_row(item)
        if not items:
            ttk.Label(self.list.content,
                      text="没有匹配的软件，试试进程名。" if query else "尚未添加软件。扫描运行中应用或手动添加。",
                      style="Muted.TLabel", padding=(8, 12)).pack(anchor="w")
        self.list.update_idletasks()
        self.list.canvas.yview_moveto(position)
        if focus_key in self._action_buttons:
            self._action_buttons[focus_key].focus_set()

    def _create_row(self, item):
        proc, name, enabled = item["process"], item["display_name"], item["enabled"]
        row = ttk.Frame(self.list.content, style="Card.TFrame", padding=(8, 5))
        row.pack(fill=tk.X, pady=(0, 3))
        row.columnconfigure(0, weight=1)
        ttk.Label(row, text=name, style="Card.TLabel", anchor="w").grid(row=0, column=0, sticky="ew")
        ttk.Label(row, text=f"{proc} · {'默认' if item['is_default'] else '自定义'} · {'已启用' if enabled else '已禁用'}",
                  style="Detail.Card.TLabel", anchor="w").grid(row=1, column=0, sticky="ew")
        actions = ttk.Frame(row, style="Card.TFrame")
        actions.grid(row=0, column=1, rowspan=2, padx=(8, 0), sticky="e")
        for index, (label, style, command) in enumerate((
            ("禁用" if enabled else "启用", "TButton" if enabled else "Primary.TButton", lambda: self._toggle(proc)),
            ("重命名", "TButton", lambda: self._rename(proc, name)),
        )):
            button = MotionButton(actions, text=label, style=style, command=command)
            button._manage_key = (proc, index)
            self._action_buttons[button._manage_key] = button
            button.pack(side=tk.LEFT, padx=(4, 0))
            button.bind("<FocusIn>", lambda event: self.list.reveal(event.widget), add="+")
        if not item["is_default"]:
            button = MotionButton(actions, text="删除", style="Danger.TButton", command=lambda: self._delete(proc, name))
            button._manage_key = (proc, 2)
            self._action_buttons[button._manage_key] = button
            button.pack(side=tk.LEFT, padx=(4, 0))
            button.bind("<FocusIn>", lambda event: self.list.reveal(event.widget), add="+")

    def _apply(self, operation, success):
        try:
            operation()
        except ConfigError as error:
            self.report(str(error), error=True)
            return False
        self.on_change()
        self.refresh()
        self.report(success)
        return True

    def _toggle(self, proc):
        self._apply(lambda: self.manager.toggle_enabled(proc), "已更新监控列表")

    def _rename(self, proc, name):
        value = DarkDialog(self.winfo_toplevel(), "重命名", f"{proc} 的显示名称", initial=name).result
        if value and value.strip():
            self._apply(lambda: self.manager.rename_display(proc, value.strip()), "已更新显示名称")

    def _delete(self, proc, name):
        if DarkDialog(self.winfo_toplevel(), "删除软件", f"确定删除「{name}」？\n历史计数会保留。", confirm=True).result:
            self._apply(lambda: self.manager.remove_custom(proc), "已删除自定义软件")

    def scan(self):
        if self._scanning:
            return
        self._scanning = True
        self.scan_button.config(text="扫描中…")
        self.scan_button.state(["disabled"])
        self.report("正在扫描可见窗口…")
        self.submit(windows_apps.discover_apps, self._scan_done, self._scan_error)

    def _scan_finished(self):
        self._scanning = False
        self.scan_button.config(text="扫描运行中应用")
        self.scan_button.state(["!disabled"])

    def _scan_error(self, error):
        self._scan_finished()
        self.report(f"扫描失败：{error}", error=True)

    def _scan_done(self, discovered):
        self._scan_finished()
        existing = self.manager.watchlist
        apps = {key: value for key, value in discovered.items() if key not in existing}
        if not apps:
            self.report("没有发现新的可监控应用")
            return
        self.report(f"发现 {len(apps)} 款新应用")
        self._pending_scan = apps
        self.show_pending_scan()

    def show_pending_scan(self):
        parent = self.winfo_toplevel()
        if self._pending_scan and self.winfo_ismapped() and parent.winfo_viewable() and parent.grab_current() is None:
            apps, self._pending_scan = self._pending_scan, None
            existing = self.manager.watchlist
            apps = {key: value for key, value in apps.items() if key not in existing}
            if apps:
                self.show_scan_dialog(apps)

    def show_scan_dialog(self, apps):
        """勾选要添加的应用"""
        parent = self.winfo_toplevel()
        dialog = new_dialog(parent, "扫描运行中应用")
        body = ttk.Frame(dialog, padding=12)
        body.pack(fill=tk.BOTH, expand=True)
        controls = ttk.Frame(body)
        controls.pack(fill=tk.X, pady=(0, 8))
        ttk.Label(controls, text=f"发现 {len(apps)} 款应用", style="Summary.TLabel").pack(side=tk.LEFT)
        variables = {}
        area = ScrollingList(body, self.motion)
        area.pack(fill=tk.BOTH, expand=True)
        dialog.bind("<MouseWheel>", area.wheel)
        import_button = None

        def sync():
            import_button.state(["!disabled"] if any(var.get() for var in variables.values()) else ["disabled"])

        def select_all(value):
            for variable in variables.values():
                variable.set(value)
            sync()

        MotionButton(controls, text="取消全选", command=lambda: select_all(False)).pack(side=tk.RIGHT)
        MotionButton(controls, text="全选", command=lambda: select_all(True)).pack(side=tk.RIGHT, padx=(4, 4))
        for proc in sorted(apps, key=lambda key: apps[key]["display"]):
            variable = tk.BooleanVar(value=True)
            variables[proc] = variable
            row = ttk.Frame(area.content, style="Card.TFrame", padding=(6, 4))
            row.pack(fill=tk.X, pady=(0, 3))
            check = ttk.Checkbutton(row, text=apps[proc]["display"], variable=variable,
                                   command=sync, style="Card.TCheckbutton")
            check.pack(fill=tk.X)
            check.bind("<FocusIn>", lambda event: area.reveal(event.widget), add="+")
            ttk.Label(row, text=proc, style="Detail.Card.TLabel").pack(fill=tk.X, padx=(20, 0))
        dialog.update_idletasks()
        area.canvas.configure(width=max(380, controls.winfo_reqwidth()),
                              height=min(230, area.content.winfo_reqheight()))

        def do_import():
            count = 0
            try:
                for proc, variable in variables.items():
                    if variable.get():
                        info = apps[proc]
                        if self.manager.add_custom(proc, info["display"], info.get("path", "")):
                            count += 1
            except ConfigError as error:
                self.on_change()
                self.refresh()
                DarkDialog(dialog, "导入失败", f"已导入 {count} 款。\n{error}")
                return
            self.on_change()
            self.refresh()
            self.report(f"已添加 {count} 款应用")
            dialog.destroy()

        actions = ttk.Frame(body)
        actions.pack(fill=tk.X, pady=(8, 0))
        import_button = MotionButton(actions, text="添加选中", style="Primary.TButton", command=do_import)
        import_button.pack(side=tk.RIGHT)
        MotionButton(actions, text="取消", command=dialog.destroy).pack(side=tk.RIGHT, padx=(0, 4))
        show_dialog(dialog, parent)

    def add_custom(self):
        parent = self.winfo_toplevel()
        dialog = new_dialog(parent, "添加自定义软件")
        body = ttk.Frame(dialog, padding=12)
        body.pack(fill=tk.BOTH, expand=True)
        MotionButton(body, text="选择程序文件 (.exe)", command=lambda: browse()).pack(anchor="w", pady=(0, 8))
        ttk.Label(body, text="进程名称").pack(anchor="w")
        entry_proc = ttk.Entry(body, width=34)
        entry_proc.pack(fill=tk.X, pady=(2, 6))
        ttk.Label(body, text="显示名称").pack(anchor="w")
        entry_name = ttk.Entry(body, width=34)
        entry_name.pack(fill=tk.X, pady=(2, 6))
        error_label = ttk.Label(body, text="", style="Muted.TLabel", wraplength=340)
        error_label.pack(fill=tk.X, pady=(0, 6))
        path = [""]

        def browse():
            selected = filedialog.askopenfilename(title="选择要监控的程序 (.exe)",
                filetypes=[("可执行文件", "*.exe"), ("所有文件", "*.*")], parent=dialog)
            if selected:
                path[0] = selected
                entry_proc.delete(0, tk.END)
                entry_proc.insert(0, os.path.basename(selected).lower())
                entry_name.delete(0, tk.END)
                entry_name.insert(0, os.path.splitext(os.path.basename(selected))[0])

        def do_add():
            proc, name = entry_proc.get().strip(), entry_name.get().strip()
            normalized = proc.lower()
            if normalized and not normalized.endswith(".exe"):
                normalized += ".exe"
            if path[0] and normalized != os.path.basename(path[0]).lower():
                error_label.config(text="进程名与所选程序不一致，请重新选择程序文件。")
                entry_proc.state(["invalid"])
                return
            try:
                if normalized in self.manager.watchlist and path[0]:
                    if DarkDialog(dialog, "关联程序路径", "此软件已在监控列表。\n仅关联此程序路径，不改变监控状态或显示名称，是否继续？", confirm=True).result:
                        self.manager.set_exe_path(normalized, path[0])
                        self.on_change()
                        self.refresh()
                        self.report("已更新程序路径")
                        dialog.destroy()
                    return
                added = self.manager.add_custom(proc, name or proc, path[0])
            except ConfigError as error:
                error_label.config(text=str(error))
                return
            if not added:
                error_label.config(text="请输入进程名；已存在的软件不能重复添加。")
                entry_proc.state(["invalid"])
                entry_proc.focus_set()
                return
            self.on_change()
            self.refresh()
            self.report(f"已添加 {name or proc}")
            dialog.destroy()

        def clear_error(event):
            if event.keysym in ("Return", "KP_Enter", "Tab", "Escape"):
                return
            entry_proc.state(["!invalid"])
            error_label.config(text="")

        entry_proc.bind("<KeyRelease>", clear_error)
        actions = ttk.Frame(body)
        actions.pack(fill=tk.X)
        MotionButton(actions, text="添加", style="Primary.TButton", command=do_add).pack(side=tk.RIGHT)
        MotionButton(actions, text="取消", command=dialog.destroy).pack(side=tk.RIGHT, padx=(0, 4))
        entry_proc.bind("<Return>", lambda event: do_add())
        entry_name.bind("<Return>", lambda event: do_add())
        show_dialog(dialog, parent)
        entry_proc.focus_set()
