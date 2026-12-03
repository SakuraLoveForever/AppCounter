# AppCounter：紧凑深色动效系统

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
