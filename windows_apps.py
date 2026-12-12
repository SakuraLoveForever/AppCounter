"""Windows 应用适配：窗口发现、进程快照和前台切换，不依赖 GUI。"""

import ctypes
from ctypes import wintypes
import os
import shutil
import subprocess
from typing import Optional

import psutil


user32 = ctypes.windll.user32
WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

# 指针宽度和返回类型必须显式声明，避免 64 位窗口句柄被 ctypes 截断。
for name, arguments, result in (
    ("GetForegroundWindow", [], wintypes.HWND),
    ("GetWindowThreadProcessId", [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)], wintypes.DWORD),
    ("IsWindowVisible", [wintypes.HWND], wintypes.BOOL),
    ("GetWindowTextLengthW", [wintypes.HWND], ctypes.c_int),
    ("GetWindowTextW", [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int], ctypes.c_int),
    ("EnumWindows", [WNDENUMPROC, wintypes.LPARAM], wintypes.BOOL),
    ("ShowWindow", [wintypes.HWND, ctypes.c_int], wintypes.BOOL),
    ("SetForegroundWindow", [wintypes.HWND], wintypes.BOOL),
):
    function = getattr(user32, name)
    function.argtypes = arguments
    function.restype = result

_SYSTEM_PROCESSES = {
    "explorer.exe", "svchost.exe", "dllhost.exe", "conhost.exe", "runtimebroker.exe",
    "shellexperiencehost.exe", "searchui.exe", "systemsettings.exe", "applicationframehost.exe",
    "textinputhost.exe", "sihost.exe", "taskmgr.exe", "ctfmon.exe", "winlogon.exe", "csrss.exe",
    "smss.exe", "services.exe", "lsass.exe", "wininit.exe",
}


def _window_pid(hwnd):
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def get_foreground_process_name() -> Optional[str]:
    """获取当前前台窗口所属的进程名（小写），失败返回 None。"""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return None
    pid = _window_pid(hwnd)
    if not pid:
        return None
    try:
        return (psutil.Process(pid).name() or "").lower() or None
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        return None


def running_names():
    """一次枚举建立运行状态快照，供整个表格复用。"""
    return {(process.info["name"] or "").lower() for process in psutil.process_iter(["name"])}


def discover_apps():
    """发现有标题、可见窗口和程序路径的应用；同进程保留最长窗口标题。"""
    discovered = {}

    def visit(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if not length:
            return True
        buffer = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buffer, length + 1)
        title = buffer.value.strip()
        pid = _window_pid(hwnd)
        if not title or not pid:
            return True
        try:
            process = psutil.Process(pid)
            name = (process.name() or "").lower()
            if not name or name in _SYSTEM_PROCESSES:
                return True
            path = process.exe()
        except (psutil.NoSuchProcess, psutil.AccessDenied, OSError):
            return True
        if path and (name not in discovered or len(title) > len(discovered[name]["display"])):
            discovered[name] = {"display": title, "path": path}
        return True

    if not user32.EnumWindows(WNDENUMPROC(visit), 0):
        raise OSError("无法枚举运行中的应用窗口")
    return discovered


def focus_or_launch(proc_name: str, exe_path: str = "") -> bool:
    """成功切到现有窗口或创建程序进程才返回 True，不将后台进程误报为聚焦成功。"""
    name = proc_name.strip().lower()
    if not name:
        return False
    pids = {process.info["pid"] for process in psutil.process_iter(["name", "pid"])
            if (process.info["name"] or "").lower() == name}
    if pids:
        windows = []

        def visit(hwnd, _lparam):
            if user32.IsWindowVisible(hwnd) and _window_pid(hwnd) in pids:
                windows.append(hwnd)
                return False
            return True

        user32.EnumWindows(WNDENUMPROC(visit), 0)
        if not windows:
            return False
        hwnd = windows[0]
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        return bool(user32.SetForegroundWindow(hwnd))

    launch_path = exe_path or shutil.which(name)
    if not launch_path or not os.path.isfile(launch_path):
        return False
    try:
        subprocess.Popen([launch_path], shell=False)
    except OSError:
        return False
    return True
