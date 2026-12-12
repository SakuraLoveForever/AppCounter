# AppCounter · 应用使用统计

轻量 Windows 桌面工具，统计你切换到微信、QQ、浏览器等应用的次数。紧凑深色界面，本地 JSON 存储，无需账号。

## 统计口径

程序定时读取前台窗口。前台窗口所属的**进程名发生变化**，且新进程已启用监控时，使用次数加一。

- 不是进程启动次数，也不是使用时长。同一进程的多个窗口之间切换，不会重复计数。
- 启动监控时的当前前台应用只作为基线，不计一次使用。
- 默认检测间隔 **1 秒**；小于检测间隔的快速切换可能无法捕获。
- 今日页面只汇总当前启用的应用；历史页面保留已禁用或已移除应用的历史计数。

## 界面与功能

- **今日统计**：使用总数、应用排行、比例条和运行状态；点击列标题排序，选中应用后打开或切换到它。
- **历史记录**：日期输入与日历、快捷日期范围、汇总排行；错误日期就地提示，不清空上一次有效查询结果。
- **软件管理**：按名称或进程搜索；扫描有可见窗口的运行中应用并勾选导入，或手动添加程序；支持启用、禁用、重命名及删除自定义项。
- **设置**：关闭窗口时缩到托盘、开机后台监控、状态栏切换提示、减少动态效果，以及检测间隔。
- **原生交互**：保留 Tk/ttk 键盘操作、勾号复选框、深色弹窗和短促动效；遵循 Windows 动画偏好。

### 界面示例

![AppCounter 主界面](screenshots/app-screenshot.png)

截图使用示例数据，不是实时统计。

## 启动

### 双击运行

双击 `AppCounter.exe`，或运行 `run.bat`。`run.bat` 优先启动同目录的 EXE，没有 EXE 时才运行源码。

源码更新后，需要重新打包并替换 EXE，双击启动才会使用新版本。替换前从系统托盘选择「退出」，不要只关闭主窗口。

### 源码运行

Windows 10 / 11；本次验证环境为 Python 3.12。

```powershell
py -3.12 -m pip install -r requirements.txt
py -3.12 main.py
```

### 命令行

```text
AppCounter.exe             GUI + 后台监控
AppCounter.exe --console   仅后台监控，无主窗口
AppCounter.exe --reset     清除全部历史计数后退出
```

源码使用 `py -3.12 main.py` 加相同参数。`--reset` **只清除计数**，不删除软件列表与设置，且不经过 GUI 确认。

## 添加应用

1. 在「软件管理」点击「扫描运行中应用」，选择要导入的应用。
2. 未发现时，点击「手动添加」，选择 `.exe` 文件，或填写任务管理器「详细信息」中的进程名。
3. 名称可自由修改；进程名会统一为小写，省略 `.exe` 时自动补齐。重复进程不能覆盖已有项。

预设包括微信（`weixin.exe`）、QQ、TIM、钉钉、飞书、WPS、Office、Chrome、Edge、Firefox、记事本、计算器、Telegram、Discord、Steam 等。文件资源管理器和 `code.exe` 默认关闭；可按本机实际进程名调整监控列表。

扫描仅覆盖有可见窗口、标题且能读取程序路径的应用，不等同于全部后台进程。系统拒绝前台切换、应用没有可见窗口或没有可用启动路径时，会显示失败提示。

## 设置与本地数据

- 检测滑块范围为 **100–5000 ms**，步进 100 ms。已有自定义间隔保留，不会被新的 1 秒默认值覆盖。
- 在设置中启用「开机时在后台启动监控」，程序在当前用户启动文件夹创建 `AppCounter.bat`；关闭选项会移除此文件。
- 开启「关闭窗口时最小化到系统托盘」后，关闭主窗口不会停止计数；从托盘菜单选择「退出」才会结束程序。
- 「在状态栏显示应用切换提示」是应用内状态栏反馈，不是 Windows 系统通知。
- 数据文件为与 EXE 或源码同目录的 `app_counter_data.json`；设置页显示实际路径。备份时先退出应用，再复制该文件。
- 保留原 JSON 格式、软件列表、历史和已有设置。写入采用同目录临时文件与原子替换；损坏文件不会被默认配置静默覆盖。读取或保存失败会显示错误，原文件保留。
- 「清除今日」不影响其他日期；「清除全部历史」保留软件列表和设置。GUI 清除操作需确认。

## 架构

不引入新 UI 框架，沿用 Tk/ttk、psutil、pystray 与 Pillow。

| 模块 | 职责 |
| --- | --- |
| `main.py` | CLI、GUI / 后台入口和启动数据错误反馈 |
| `config.py` | 配置与计数、线程安全快照、写事务和原子保存 |
| `monitor.py` | 前台切换计数、回调、可中断监控线程 |
| `windows_apps.py` | Win32 窗口与进程适配、应用发现、打开或聚焦 |
| `gui.py` | 页面组合、主线程事件派发、刷新和退出生命周期 |
| `ui/today.py`、`ui/history.py` | 今日与历史页面 |
| `ui/manage.py`、`ui/settings.py` | 软件管理与设置页面 |
| `ui/stats.py`、`ui/components.py` | 统计转换、增量排行表及共享控件 |
| `ui/theme.py`、`ui/dialogs.py`、`ui/date_picker.py`、`ui/tray.py` | 设计样式、弹窗、日期选择与托盘 |
| `ui_motion.py` | 可取消动效与减少动态效果支持 |

后台线程只发布事件，不直接调用 Tk。页面状态和统计逻辑分别测试；个人数据不用于测试。

设计规范见 [design-system/appcounter/MASTER.md](design-system/appcounter/MASTER.md)。

## 开发验证与打包

在项目根目录运行。GUI 测试需要可用的 Windows 桌面，会创建隔离测试窗口。

```powershell
py -3.12 -m unittest discover -s tests -v
git diff --check
```

打包工具为 PyInstaller，不属于运行时依赖：

```powershell
py -3.12 -m pip install pyinstaller
py -3.12 -m PyInstaller --noconfirm --onefile --windowed --name AppCounter --icon icon.ico --add-data "icon.ico:." --exclude-module numpy main.py
```

`--exclude-module numpy` 排除本机可能安装、但本项目未使用的可选包，避免引入额外包体；本机构建曾在分析 NumPy 时出现 `MemoryError`。

产物在 `dist/AppCounter.exe`。关闭旧进程后将新 EXE 复制到项目根目录，保留原 `app_counter_data.json`。打包与源码应在同一盘符工作目录完成。
