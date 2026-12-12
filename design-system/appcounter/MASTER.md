# AppCounter：紧凑深色动效系统

## 2026-12-12 架构与界面升级

本节是当前实现规范；下方 2026-12-03 的性能数据仅是历史基线，不代表新版实测。

- **产品方向**：Windows 桌面专用的紧凑深夜蓝数据工具。继续使用原生 Tk/ttk、四个标签、640×420 默认窗口、560×340 最小窗口及 Tk DPI 缩放；不增加横幅、侧栏、无意义的空白卡片、移动端布局或新的 UI 依赖。
- **配色**：背景 `#111722`、面板 `#192332`、细边 `#2b3a50`、按钮 `#25344b`、悬停 `#344964`、选中 `#244568`、强调 `#a8ceff`、成功 `#95dfbd`、危险 `#ffafb8`、正文 `#edf4ff`、次要文字 `#a8b8cf`。状态不得只用颜色表达。
- **字体**：Microsoft YaHei UI；正文 10pt，次要/按钮 9pt，数值 16pt 加粗。等宽内容仅进程名和数据路径，不引入网络字体。
- **间距与布局**：页面边距 10px，主分组间距 8px，紧密控件间距 4px，按钮水平内边距 9px、垂直 4px。表格行高以字体行距加 6px 计算，默认缩放约 25px；两条工具栏优先于把所有操作挤在同一行。可伸缩列吸收剩余宽度，长进程名允许截断并可横向滚动。设置页只显示三个分组标题，不追加重复的本地存储说明。
- **形状与阴影**：桌面数据界面采用平面 0–2px 视觉圆角和 1px 分隔线，不模拟网页大圆角与重阴影，不修改原生标题栏尺寸。ttk 的白色凸起边缘移除，保留清晰的焦点边框。
- **导航与组件**：统一的 14px 几何线性页签图标，随字体缩放、由 Pillow 本地绘制；文字标签仍是主要语义。Notebook 保留 Ctrl+Tab 和原生键盘访问，移除 clam 凸起页签边框，选中和未选中均为零 expand，图标文字保持同一基线、不随切换位移，浅蓝短滑动指示条标识选中。重要动作每组最多一个主要按钮；重置/删除使用柔红文字并确认。选中复选框必须为勾号。
- **页面层次**：今日页以紧凑概览和排行表格为主，细条表达相对次数；历史页显示查询范围、摘要与排行；管理页采用搜索/清除/结果数、固定操作行和紧密列表；设置按监控、行为与数据分组，危险操作独立。底部状态条显示监控运行、实际检测间隔和操作反馈，不放标语。
- **状态规范**：明确加载、空监控列表、搜索无结果、无历史、无扫描发现、错误和禁用状态。扫描中按钮禁用并显示“扫描中”；不重复启动任务。保存失败保留当前窗口和旧文件，显示具体失败；重复添加不覆盖已有项。键盘焦点使用浅蓝边框，悬停/按下保持布局不变，Enter/Space 使用原生按钮行为。
- **动效**：沿用按钮 110ms、页签 200ms、数字 220ms、弹窗 160ms、滚动 140ms 的可中断动画；快速反向取消旧目标。减少动态开关和 Windows 客户区动画偏好优先；隐藏窗口不持续扫描/绘制，恢复立即同步数据。
- **职责边界**：`gui.py` 仅组合页面、队列调度与生命周期；每页持有自己的控件/交互；`ui.theme` 管主题，`ui.dialogs` 管模态行为，`ui.tray` 管 Windows 托盘，`windows_apps` 管系统进程/窗口能力，`ConfigManager` 管线程安全和原子落盘。后台线程只投递普通消息，禁止访问 Tk。
- **复用取舍**：沿用 Tcl/Tk（Python 分发许可）、Pillow（本机构建 12.2.0，MIT-CMU）、pystray（LGPL-3.0）和 psutil（BSD-3-Clause），不复制第三方控件代码、不新增依赖。参考 UI UX Pro Max 的可访问性、可取消交互和焦点准则，而不迁移到 Web 技术栈。官方 Tk 事件模型和 pystray Windows 线程文档支持此边界；上游 pystray issue #94 提醒托盘停止须做实际验证，不把线程启动视为功能成功。
- **验收**：临时数据、模拟监控/自启与托盘；检查四页、空/错误/加载、重复添加、搜索、日期格式和范围、启禁用/重命名/删除、确认、键盘、缩放、最小窗口、快速切换、隐藏恢复、动画中关闭。默认 1s 与旧自定义值不变；用户 JSON 不参与测试。源码、打包与真实托盘操作分开报告。

本轮参考：[UI UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill)、[Tkinter 线程模型](https://docs.python.org/3.12/library/tkinter.html#threading-model)、[ttk Treeview](https://docs.python.org/3.12/library/tkinter.ttk.html#treeview)、[pystray Windows 用法](https://pystray.readthedocs.io/en/latest/usage.html)、[托盘停止上游问题 #94](https://github.com/moses-palmer/pystray/issues/94)。

日期：2026-12-03。用户选择：直接实现“精致、有感、不拖慢操作”。

## 方向与边界

- 延续现有 Windows Tkinter/ttk 四页布局、深色模式和紧凑密度。
- 主窗口以现有 640×420 为基准，最小 560×340，沿用 Tk DPI 缩放。
- 保留监控计数、历史、软件管理、设置、托盘、勾号复选框和数据格式。
- 不换框架，不引入 Web 动画库，不添加循环霓虹、粒子、全屏装饰或大块留白。
- 使用既有字体 Microsoft YaHei UI，正文 10pt、次要文本 9pt。
- 沿用现有语义颜色：背景 #141820，卡片 #1d2430，边框 #303a4b，正文 #edf1f7，次要文本 #a6b2c5，强调 #a4c6ff，成功 #91d6b2，危险 #ffb0b8。

## 动效与交互

1. 标签页：原生 Notebook 保留键盘导航；添加轻巧的滑动选中指示，约 180–220ms ease-out。内容立即响应，动画不拦截输入。
2. 按钮：悬停、按下、释放的颜色过渡，约 90–140ms；焦点轮廓保留，禁用状态清楚，布局不跳动。
3. 今日总数：数据变化时约 220ms 数值过渡，最终值准确，快速连续更新以最新目标为准；稳定数据不重复播放。
4. 自绘弹窗：约 140–180ms 短淡入，保留模态、Escape、Enter 和焦点逻辑；原生文件选择器不改动。
5. 软件管理和扫描列表：短程平滑滚轮，累积连续输入，反向及时响应；不夺取其他标签或弹窗的滚动。
6. 减少动态效果：尊重 Windows 客户区动画偏好，提供持久化的“减少动态效果”开关；关闭动画时仍立即完成操作。
7. 仅交互或数据变化触发动画。隐藏窗口不持续绘制。退出/销毁控件及时取消动画回调。

## 性能与可见状态

- 今日刷新只枚举一次进程名；使用现有 psutil 的 process_iter(attrs=["name"])。
- 保持 Treeview 行标识，增量更新、重排和删除，保留选中项、键盘焦点与滚动位置。
- 测试空数据、搜索无结果、错误弹窗、按钮禁用/悬停/焦点、快速切换、动画中关闭、最小窗口和 DPI。
- Tk/ttk 保持原生事件循环：after() 调度，单调时钟插值，不在生产动画里 sleep() 或循环 update()。

## 复用取舍

| 候选 | 采用方式 | 成本与取舍 |
| --- | --- | --- |
| Python Tkinter / ttk | 采用现有 after、样式、Notebook、Canvas、窗口 alpha | 无新增依赖；只补小规模插值和绑定；Python/Tcl/Tk 既有分发许可不变 |
| CustomTkinter | 不接入 | MIT；替换现有控件会扩大范围，并不直接解决当前列表刷新 |
| ttkbootstrap | 不接入 | MIT；主题和控件库与当前已完成的紧凑深色主题重叠 |

查询日期 2026-12-03。官方仓库、文档和两款候选的 MIT LICENSE 已查阅；GitHub 元数据 API 本次返回 403 rate limit exceeded，Star、代码维护和发布精确日期未核实，不作为选择依据。已有标准库满足需求，避免新增依赖和主题迁移。

## 实测性能基线

本机 28 款已启用应用，真实进程列表，只读扫描；预热一次后各测 5 次。

- 原始逐应用枚举：194.254、253.832、309.736、282.071、224.112ms；中位数 253.832ms。
- 单次进程名快照：6.233、7.042、5.874、7.849、44.891ms；中位数 7.042ms。
- 此为进程扫描局部微基准，不代表整页绘制耗时或动画帧率。数据显示当前刷新确有可避免的主线程阻塞。

参考（本次已联网查阅）：
- [UI UX Pro Max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill)：有意义的动效、键盘焦点、减少动态效果、稳定布局。
- [Tkinter 事件模型](https://docs.python.org/3/library/tkinter.html#threading-model)
- [CPython 3.12 Tkinter 实现](https://github.com/python/cpython/blob/3.12/Lib/tkinter/__init__.py)
- [Windows SPI_GETCLIENTAREAANIMATION](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-systemparametersinfow)
- [psutil](https://psutil.io/)
- [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter)，[MIT 许可](https://github.com/TomSchimansky/CustomTkinter/blob/master/LICENSE)
- [ttkbootstrap](https://github.com/israel-dryer/ttkbootstrap)，[MIT 许可](https://github.com/israel-dryer/ttkbootstrap/blob/master/LICENSE)
