"""
配置与数据持久化模块
管理监控列表、计数数据、应用设置的读写
"""

import json
import os
import sys
import copy
import tempfile
import threading
import time
from datetime import date
from typing import Dict

# 数据文件路径（与 exe/脚本 同目录，方便管理）
if getattr(sys, "frozen", False):
    DATA_DIR = os.path.dirname(sys.executable)
else:
    DATA_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(DATA_DIR, "app_counter_data.json")

# 开机自启文件夹
STARTUP_DIR = os.path.join(os.environ.get("APPDATA", ""),
                           r"Microsoft\Windows\Start Menu\Programs\Startup")
STARTUP_BAT = os.path.join(STARTUP_DIR, "AppCounter.bat")

# 默认监控的常见软件（进程名 -> 显示名）
DEFAULT_WATCHLIST: Dict[str, dict] = {
    "weixin.exe":     {"display_name": "微信",        "enabled": True, "is_default": True},
    "qq.exe":         {"display_name": "QQ",          "enabled": True, "is_default": True},
    "tim.exe":        {"display_name": "TIM",         "enabled": True, "is_default": True},
    "dingtalk.exe":   {"display_name": "钉钉",        "enabled": True, "is_default": True},
    "feishu.exe":     {"display_name": "飞书",        "enabled": True, "is_default": True},
    "wps.exe":        {"display_name": "WPS Office",  "enabled": True, "is_default": True},
    "winword.exe":    {"display_name": "Word",        "enabled": True, "is_default": True},
    "excel.exe":      {"display_name": "Excel",        "enabled": True, "is_default": True},
    "powerpnt.exe":   {"display_name": "PowerPoint",  "enabled": True, "is_default": True},
    "chrome.exe":     {"display_name": "Chrome 浏览器", "enabled": True, "is_default": True},
    "msedge.exe":     {"display_name": "Edge 浏览器",   "enabled": True, "is_default": True},
    "firefox.exe":    {"display_name": "Firefox 浏览器","enabled": True, "is_default": True},
    "notepad.exe":    {"display_name": "记事本",       "enabled": True, "is_default": True},
    "calc.exe":       {"display_name": "计算器",       "enabled": True, "is_default": True},
    "vscode.exe":     {"display_name": "VS Code",     "enabled": True, "is_default": True},
    "code.exe":       {"display_name": "VS Code (Insiders)", "enabled": False, "is_default": True},
    "explorer.exe":   {"display_name": "文件资源管理器", "enabled": False, "is_default": True},
    "telegram.exe":   {"display_name": "Telegram",    "enabled": True, "is_default": True},
    "discord.exe":    {"display_name": "Discord",     "enabled": True, "is_default": True},
    "steam.exe":      {"display_name": "Steam",       "enabled": True, "is_default": True},
}

DEFAULT_SETTINGS = {
    "start_with_windows": False,
    "minimize_to_tray": True,
    "poll_interval_ms": 1000,
    "show_notifications": True,
}


class ConfigError(OSError):
    """配置无法读取或安全保存；原文件不会被默认数据覆盖。"""


class ConfigManager:
    """线程安全的配置与计数存储，公开读取接口返回独立快照。"""

    def __init__(self, path=None):
        self.path = os.path.abspath(os.fspath(path if path is not None else DATA_FILE))
        self._lock = threading.RLock()
        self._last_error = ""
        self._data = self._load()

    # ---- 内部加载/保存 ----

    def _load(self) -> dict:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except FileNotFoundError:
            return self._default_data()
        except (json.JSONDecodeError, UnicodeError, OSError) as error:
            raise ConfigError(f"无法读取数据文件 {self.path}：{error}。原文件已保留。") from error
        try:
            self._validate(data)
        except (TypeError, ValueError) as error:
            raise ConfigError(f"数据文件格式错误 {self.path}：{error}。原文件已保留。") from error
        # 合并新增的默认软件
        return self._merge_defaults(data)

    @staticmethod
    def _validate(data):
        if not isinstance(data, dict):
            raise ValueError("根节点必须是对象")
        for key in ("watchlist", "counts", "settings"):
            if not isinstance(data.get(key, {}), dict):
                raise ValueError(f"{key} 必须是对象")
        for proc, info in data.get("watchlist", {}).items():
            if not isinstance(info, dict) or not isinstance(info.get("display_name", proc), str):
                raise ValueError(f"{proc} 的软件信息无效")
            if not isinstance(info.get("exe_path", ""), str):
                raise ValueError(f"{proc} 的程序路径无效")
        for day, daily in data.get("counts", {}).items():
            if not isinstance(daily, dict) or any(type(count) is not int or count < 0 for count in daily.values()):
                raise ValueError(f"{day} 的计数无效")
        interval = data.get("settings", {}).get("poll_interval_ms", 1000)
        if type(interval) is not int or interval < 100:
            raise ValueError("检测间隔必须是至少 100 ms 的整数")

    def _default_data(self) -> dict:
        return {
            "watchlist": copy.deepcopy(DEFAULT_WATCHLIST),
            "counts": {},
            "settings": dict(DEFAULT_SETTINGS),
        }

    def _merge_defaults(self, data: dict) -> dict:
        """将新增的默认软件合并到已有配置中"""
        existing = data.get("watchlist", {})
        for proc, info in DEFAULT_WATCHLIST.items():
            if proc not in existing:
                existing[proc] = dict(info)
        data["watchlist"] = existing
        # 合并新增的设置项
        saved_settings = data.get("settings", {})
        for key, val in DEFAULT_SETTINGS.items():
            if key not in saved_settings:
                saved_settings[key] = val
        data["settings"] = saved_settings
        data.setdefault("counts", {})
        return data

    def save(self):
        """保存数据到磁盘；先关闭同目录临时文件，再原子替换旧文件。"""
        with self._lock:
            temporary_path = None
            try:
                with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=os.path.dirname(self.path),
                                                 prefix=".appcounter-", suffix=".tmp", delete=False) as f:
                    temporary_path = f.name
                    json.dump(self._data, f, ensure_ascii=False, indent=2)
                    f.flush()
                    os.fsync(f.fileno())
                for attempt in range(4):
                    try:
                        os.replace(temporary_path, self.path)
                        break
                    except PermissionError as error:
                        # 本机并发落盘测试复现 Windows 瞬时共享锁；只重试已知错误，不改用非原子覆盖。
                        if os.name != "nt" or getattr(error, "winerror", None) not in (5, 32) or attempt == 3:
                            raise
                        time.sleep(0.02 * (attempt + 1))
                self._last_error = ""
            except (OSError, TypeError, ValueError) as error:
                self._last_error = f"无法保存数据文件 {self.path}：{error}。原文件已保留。"
                raise ConfigError(self._last_error) from error
            finally:
                if temporary_path is not None and os.path.exists(temporary_path):
                    try:
                        os.remove(temporary_path)
                    except OSError:
                        pass

    @property
    def last_error(self):
        with self._lock:
            return self._last_error

    def _commit(self, change):
        """一次写事务；保存失败时恢复内存，避免 UI 显示未持久化的成功状态。"""
        with self._lock:
            previous = copy.deepcopy(self._data)
            try:
                result = change(self._data)
                self.save()
                return result
            except Exception:
                self._data = previous
                raise

    # ---- 监控列表 CRUD ----

    @property
    def watchlist(self) -> Dict[str, dict]:
        """返回 {proc_name: {display_name, enabled, is_default}}"""
        with self._lock:
            return copy.deepcopy(self._data["watchlist"])

    def get_enabled_processes(self) -> Dict[str, str]:
        """返回已启用的 {proc_name: display_name}"""
        return {
            p: info.get("display_name", p)
            for p, info in self.watchlist.items()
            if info.get("enabled", True)
        }

    def get_all_processes(self) -> list:
        """返回所有监控项列表，按显示名排序"""
        items = []
        for proc, info in self.watchlist.items():
            items.append({
                "process": proc,
                "display_name": info.get("display_name", proc),
                "enabled": info.get("enabled", True),
                "is_default": info.get("is_default", False),
                "exe_path": info.get("exe_path", ""),
            })
        items.sort(key=lambda x: (not x["enabled"], x["display_name"]))
        return items

    def get_exe_path(self, process_name: str) -> str:
        """获取应用的 exe 路径（用于启动）"""
        proc = process_name.strip().lower()
        with self._lock:
            return self._data["watchlist"].get(proc, {}).get("exe_path", "")

    def set_exe_path(self, process_name: str, exe_path: str):
        """设置应用的 exe 路径"""
        proc = process_name.strip().lower()
        with self._lock:
            if proc in self._data["watchlist"]:
                self._commit(lambda data: data["watchlist"][proc].update(exe_path=exe_path))

    def add_custom(self, process_name: str, display_name: str, exe_path: str = ""):
        """添加自定义软件"""
        proc = process_name.strip().lower()
        if not proc:
            return False
        if not proc.endswith(".exe"):
            proc += ".exe"
        with self._lock:
            if proc in self._data["watchlist"]:
                return False
            self._commit(lambda data: data["watchlist"].update({proc: {
                "display_name": display_name.strip() or proc,
                "enabled": True,
                "is_default": False,
                "exe_path": exe_path,
            }}))
            return True

    def remove_custom(self, process_name: str):
        """删除自定义软件（只能删除非默认的）"""
        proc = process_name.strip().lower()
        with self._lock:
            if proc in self._data["watchlist"] and not self._data["watchlist"][proc].get("is_default", False):
                self._commit(lambda data: data["watchlist"].pop(proc))

    def toggle_enabled(self, process_name: str) -> bool:
        """切换启用/禁用状态，返回新状态"""
        proc = process_name.strip().lower()
        with self._lock:
            if proc in self._data["watchlist"]:
                current = self._data["watchlist"][proc].get("enabled", True)
                self._commit(lambda data: data["watchlist"][proc].update(enabled=not current))
                return not current
            return True

    def rename_display(self, process_name: str, new_name: str):
        """重命名显示名称"""
        proc = process_name.strip().lower()
        with self._lock:
            if proc in self._data["watchlist"] and new_name.strip():
                self._commit(lambda data: data["watchlist"][proc].update(display_name=new_name.strip()))

    # ---- 计数 ----

    @property
    def counts(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._data["counts"])

    def record_launch(self, process_name: str):
        """记录一次使用（窗口被激活/切换到前台）"""
        today = date.today().isoformat()
        def increment(data):
            daily = data["counts"].setdefault(today, {})
            daily[process_name] = daily.get(process_name, 0) + 1
        self._commit(increment)

    def get_today_counts(self) -> Dict[str, int]:
        """获取今日计数 {proc: count}"""
        today = date.today().isoformat()
        with self._lock:
            return dict(self._data["counts"].get(today, {}))

    def get_history(self, days: int = 30) -> Dict[str, Dict[str, int]]:
        """获取最近 N 天的历史数据 {date_str: {proc: count}}"""
        from datetime import timedelta

        result = {}
        today = date.today()
        with self._lock:
            for i in range(days):
                d = (today - timedelta(days=i)).isoformat()
                if d in self._data["counts"]:
                    result[d] = dict(self._data["counts"][d])
        return result

    def get_total_counts(self) -> Dict[str, int]:
        """获取总计 {proc: total_count}"""
        totals: Dict[str, int] = {}
        with self._lock:
            for daily in self._data["counts"].values():
                for proc, cnt in daily.items():
                    totals[proc] = totals.get(proc, 0) + cnt
        # 按次数降序排列
        return dict(sorted(totals.items(), key=lambda x: x[1], reverse=True))

    def get_range_counts(self, start: str, end: str) -> Dict[str, int]:
        """获取日期范围内的总计 {proc: total}"""
        totals: Dict[str, int] = {}
        with self._lock:
            for day_str, daily in self._data["counts"].items():
                if start <= day_str <= end:
                    for proc, cnt in daily.items():
                        totals[proc] = totals.get(proc, 0) + cnt
        return dict(sorted(totals.items(), key=lambda x: x[1], reverse=True))

    def reset_today(self):
        """重置今日计数"""
        today = date.today().isoformat()
        with self._lock:
            if today in self._data["counts"]:
                self._commit(lambda data: data["counts"].pop(today))

    def reset_all(self):
        """清除所有历史计数"""
        self._commit(lambda data: data.update(counts={}))

    # ---- 设置 ----

    @property
    def settings(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._data["settings"])

    def get_setting(self, key: str, default=None):
        with self._lock:
            return copy.deepcopy(self._data["settings"].get(key, default))

    def set_setting(self, key: str, value):
        self._commit(lambda data: data["settings"].update({key: value}))

    # ---- 开机自启 ----

    def get_startup_enabled(self) -> bool:
        """检查开机自启是否已启用"""
        return os.path.exists(STARTUP_BAT)

    def enable_startup(self, exe_path: str = ""):
        """启用开机自启：在启动文件夹创建批处理"""
        if not exe_path and getattr(sys, "frozen", False):
            command = f'"{sys.executable}"'
        elif not exe_path:
            # 源码运行时，指向 main.py
            script_dir = os.path.dirname(os.path.abspath(__file__))
            script = os.path.join(script_dir, "main.py")
            command = f'"{sys.executable}" "{script}"'
        else:
            command = f'"{exe_path}"'
        try:
            os.makedirs(STARTUP_DIR, exist_ok=True)
            bat_content = (
                f'@echo off\r\n'
                f'chcp 65001 >nul\r\n'
                f'start "" {command} --console\r\n'
            )
            with open(STARTUP_BAT, "w", encoding="utf-8", newline="") as f:
                f.write(bat_content)
            return True
        except OSError:
            return False

    def disable_startup(self):
        """禁用开机自启：删除启动文件夹的批处理"""
        try:
            if os.path.exists(STARTUP_BAT):
                os.remove(STARTUP_BAT)
            return True
        except OSError:
            return False
