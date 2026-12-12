"""
AppCounter - 应用前台切换次数统计
===============================
监控前台窗口所属进程名的变化，记录切换到已启用应用的次数。

用法:
    python main.py              # 正常启动（GUI + 后台监控）
    python main.py --console    # 仅后台监控（无 GUI，适合开机自启）
    python main.py --reset      # 清除全部历史计数，保留软件列表与设置
"""

import argparse
import sys
import os

# 确保能找到同目录的模块
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import ConfigError, ConfigManager
from monitor import ProcessMonitor


def run_gui():
    """启动完整 GUI 模式"""
    from gui import AppCounterGUI

    config = ConfigManager()
    monitor = ProcessMonitor(config)

    app = AppCounterGUI(config, monitor)
    app.run()


def run_console():
    """仅后台监控模式（无 GUI）"""
    import time

    config = ConfigManager()
    monitor = ProcessMonitor(config)

    print("=" * 50)
    print("  AppCounter - 后台监控模式")
    print("=" * 50)
    print(f"  监控进程数: {len(config.get_enabled_processes())}")
    print(f"  数据文件: {config.path}")
    print(f"  按 Ctrl+C 退出")
    print("=" * 50)

    # 注册回调：打印使用信息
    def on_launch(proc_name, display_name):
        print(f"  [使用] {display_name} ({proc_name})")

    monitor.add_callback(on_launch)
    monitor.start()

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n  正在退出...")
    finally:
        monitor.stop()
        config.save()
        print("  已退出。")


def main():
    parser = argparse.ArgumentParser(
        description="AppCounter - 统计切换到已启用应用的前台次数",
    )
    parser.add_argument(
        "--console", "-c",
        action="store_true",
        help="仅后台监控模式（无 GUI）",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="清除全部历史计数后退出，保留软件列表与设置",
    )
    args = parser.parse_args()

    try:
        if args.reset:
            config = ConfigManager()
            config.reset_all()
            print("全部历史计数已清除，软件列表与设置已保留。")
        elif args.console:
            run_console()
        else:
            run_gui()
    except ConfigError as error:
        if args.console or args.reset:
            print(str(error), file=sys.stderr)
        else:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, str(error), "AppCounter 数据错误", 0x10)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
