"""
进程监控引擎（窗口焦点检测模式）
通过检测前台窗口切换来判断用户是否在使用某个应用。
每次用户切换窗口焦点到目标应用时，计数 +1。

原理：轮询 GetForegroundWindow()，检测前台窗口所属进程是否变化。
"""

import time
import threading
from typing import Callable, Dict, List, Optional

from config import ConfigManager
from windows_apps import get_foreground_process_name
import windows_apps

# 同一应用两次计数之间的最短间隔（秒）
# 设为 0 表示每次焦点切换到目标应用都计数
DEBOUNCE_SECONDS = 0.0

# 默认轮询间隔（秒），运行时可通过 config.settings["poll_interval_ms"] 调整
DEFAULT_POLL_INTERVAL = 1.0


class ProcessMonitor:
    """监控前台窗口切换，记录应用使用次数；系统调用交给 Windows 适配模块。"""

    def __init__(self, config: ConfigManager):
        self._config = config
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._last_foreground_proc: Optional[str] = None   # 上一次的前台进程名
        self._last_count_time: Dict[str, float] = {}        # proc_name -> 上次计数的时间戳
        self._lock = threading.Lock()
        self._lifecycle_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._on_launch_callbacks: List[Callable[[str, str], None]] = []
        self._last_error = ""

    # ---- 回调机制 ----

    def add_callback(self, cb: Callable[[str, str], None]):
        """注册回调：cb(process_name, display_name) 在检测到使用时调用"""
        with self._lock:
            self._on_launch_callbacks.append(cb)

    def remove_callback(self, cb: Callable[[str, str], None]):
        with self._lock:
            if cb in self._on_launch_callbacks:
                self._on_launch_callbacks.remove(cb)

    def _fire_callbacks(self, proc_name: str, display_name: str):
        with self._lock:
            callbacks = list(self._on_launch_callbacks)
        for cb in callbacks:
            try:
                cb(proc_name, display_name)
            except Exception as error:
                print(f"[ProcessMonitor] 回调异常: {error}")

    # ---- 核心检测 ----

    def _scan(self):
        """检测前台窗口是否切换到了目标应用"""
        with self._lock:
            proc_name = get_foreground_process_name()
            if proc_name is None:
                return

            # 只有进程名变化时才处理
            if proc_name == self._last_foreground_proc:
                return
            self._last_foreground_proc = proc_name

            # 检查是否在监控列表中
            enabled = self._config.get_enabled_processes()
            if proc_name not in enabled:
                return

            display_name = enabled[proc_name]
            now = time.monotonic()
            # 防抖：同一应用短时间内不重复计数
            last_time = self._last_count_time.get(proc_name, 0)
            if now - last_time < DEBOUNCE_SECONDS:
                return
            self._config.record_launch(proc_name)
            self._last_count_time[proc_name] = now

        self._fire_callbacks(proc_name, display_name)

    def _run_loop(self):
        """后台监控循环"""
        try:
            # 初始化：记录当前前台进程（避免启动时误计数）
            self.refresh_baseline()
            while not self._stop_event.is_set():
                try:
                    self._scan()
                except Exception as error:
                    self._last_error = str(error)
                    print(f"[ProcessMonitor] 扫描异常: {error}")
                # 动态读取轮询间隔（毫秒），最小 100ms
                interval_ms = max(100, self._config.get_setting("poll_interval_ms", 1000))
                if self._stop_event.wait(interval_ms / 1000.0):
                    break
        finally:
            with self._lifecycle_lock:
                self._running = False

    # ---- 公开接口 ----

    def start(self):
        """启动监控；旧线程尚未退出时不会创建第二个监控线程。"""
        with self._lifecycle_lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._running = True
            self._thread = threading.Thread(target=self._run_loop, daemon=True, name="ProcessMonitor")
            self._thread.start()

    def stop(self):
        """停止监控；Event 唤醒长检测间隔，退出无需等待下一轮轮询。"""
        with self._lifecycle_lock:
            self._running = False
            self._stop_event.set()
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join()

    @property
    def is_running(self) -> bool:
        with self._lifecycle_lock:
            return self._running

    @property
    def last_error(self):
        return self._last_error

    def refresh_baseline(self):
        """重置当前前台进程基线（添加/移除监控目标后调用）"""
        with self._lock:
            self._last_foreground_proc = get_foreground_process_name()
            # 清空防抖计时器
            self._last_count_time.clear()

    # ---- 启动/聚焦 ----

    @staticmethod
    def focus_or_launch(proc_name: str, exe_path: str = "") -> bool:
        """
        如果进程已运行，将其主窗口拉到前台；否则启动它。
        返回 True 表示成功聚焦或启动了。
        """
        return windows_apps.focus_or_launch(proc_name, exe_path)
