"""
mouse_detector.py
使用 pynput 监听鼠标侧键（XButton1 / XButton2）
"""
from pynput import mouse


class MouseDetector:
    """监听鼠标侧键事件"""

    def __init__(self, on_press, on_release, button="mouse5"):
        """
        :param on_press: 侧键按下时的回调
        :param on_release: 侧键松开时的回调
        :param button: "mouse4" = XButton1（前侧键）, "mouse5" = XButton2（后侧键）
        """
        self.on_press = on_press
        self.on_release = on_release
        self._target = mouse.Button.x2 if button.lower() == "mouse5" else mouse.Button.x1
        self._pressed = False
        self._listener = None

    def start(self):
        """开始监听"""
        self._listener = mouse.Listener(on_click=self._on_click)
        self._listener.start()
        print(f"[MouseDetector] 已启动，监听: {self._target.name}")

    def stop(self):
        """停止监听"""
        if self._listener:
            self._listener.stop()

    def _on_click(self, x, y, button, pressed):
        if button != self._target:
            return
        if pressed and not self._pressed:
            self._pressed = True
            self.on_press()
        elif not pressed and self._pressed:
            self._pressed = False
            self.on_release()
