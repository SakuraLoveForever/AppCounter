"""Windows-only tray lifecycle; callbacks publish messages, never call Tk."""
import threading

from PIL import Image, ImageDraw


class TrayController:
    def __init__(self, publish):
        self.publish = publish
        self.icon = None
        self.thread = None
        self._ready = threading.Event()
        self._stopping = threading.Event()

    @property
    def ready(self):
        return self._ready.is_set() and self.thread is not None and self.thread.is_alive()

    def start(self):
        if self.thread is not None and self.thread.is_alive():
            return
        import pystray

        # 生成一个简单图标
        image = Image.new("RGBA", (64, 64), (25, 35, 50, 255))
        draw = ImageDraw.Draw(image)
        for x, top in ((13, 34), (28, 23), (43, 12)):
            draw.rounded_rectangle((x, top, x + 8, 51), radius=2, fill="#a8ceff")
        self._ready.clear()
        self._stopping.clear()
        self.icon = pystray.Icon("AppCounter", image, "AppCounter - 应用使用统计",
            pystray.Menu(
                pystray.MenuItem("显示主窗口", lambda icon, item: self.publish("show"), default=True),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("退出", lambda icon, item: self.publish("quit"))))
        icon = self.icon

        def setup(ready_icon):
            try:
                # setup runs only after pystray's message loop is ready. This
                # also closes a start-then-immediately-stop race before run().
                if self._stopping.is_set():
                    ready_icon.stop()
                    return
                ready_icon.visible = True
                if self._stopping.is_set():
                    ready_icon.stop()
                else:
                    self._ready.set()
            except Exception as error:
                self.publish("tray_error", str(error))

        def run():
            try:
                icon.run(setup=setup)
            except Exception as error:
                self.publish("tray_error", str(error))
            finally:
                self._ready.clear()

        self.thread = threading.Thread(target=run, daemon=True, name="AppCounterTray")
        self.thread.start()

    def stop(self):
        self._stopping.set()
        self._ready.clear()
        if self.icon is not None:
            self.icon.stop()
        if self.thread is not None:
            self.thread.join(timeout=1)
