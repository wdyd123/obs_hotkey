"""
main.py
OBS 窗口录制热键工具 - 主入口

按住鼠标侧键 → 检测鼠标下的窗口 → 用 OBS 录制该窗口
松开鼠标侧键 → 停止录制
"""
import json
import os
import threading
import time

from window_detector import get_window_at_cursor
from mouse_detector import MouseDetector
from obs_controller import OBSController

_SOURCE_NAME = "_obs_hotkey_capture"


def load_config(path=None):
    if path is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


class OBSHotkeyApp:
    """主应用：串联窗口检测、鼠标监听、OBS 控制"""

    def __init__(self, config):
        self.config = config
        self.obs = OBSController(
            host=config["obs"]["host"],
            port=config["obs"]["port"],
            password=config["obs"].get("password", ""),
        )
        self.scene_name = config.get("fallback_scene", "Record Active Window")
        self._busy = False

    def on_press(self):
        """鼠标侧键按下 → 检测窗口 → 更新源 → 录制"""
        if self._busy or self.obs.is_recording:
            return
        self._busy = True
        threading.Thread(target=self._record_flow, daemon=True).start()

    def on_release(self):
        """鼠标侧键松开 → 停止录制"""
        if self.obs.is_recording:
            self.obs.stop_recording()
        self._busy = False

    def _record_flow(self):
        """录制流程（在独立线程中运行）"""
        try:
            # 1. 检测窗口
            hwnd, title, cls, exe = get_window_at_cursor()
            if not hwnd or not title:
                print("[App] 未检测到有效窗口")
                self._busy = False
                return

            window_str = f"{title}:{cls}:{exe}"
            print(f"[App] 录制窗口: {title} [{cls}] ({exe})")

            # 2. 更新采集源窗口配置
            if not self.obs.update_window(self.scene_name, _SOURCE_NAME, window_str):
                self._busy = False
                return

            # 3. 切换到录制场景
            self.obs.switch_scene(self.scene_name)

            # 4. 开始录制（内部等 2 秒让 OBS 初始化采集）
            self.obs.start_recording()

        except Exception as e:
            print(f"[App] 录制流程异常: {e}")
        finally:
            self._busy = False

    def run(self):
        print("=" * 52)
        print("   OBS 窗口录制热键工具")
        print("=" * 52)
        print(f"  监听按键 : {self.config.get('mouse_button', 'mouse5')}")
        print(f"  OBS 地址 : {self.config['obs']['host']}:{self.config['obs']['port']}")
        print(f"  录制场景 : {self.scene_name}")
        print("=" * 52)

        # 连接 OBS
        if not self.obs.start():
            print("\n[错误] 无法连接 OBS")
            return

        # 一次性创建场景和采集源
        if not self.obs.setup_scene(self.scene_name, _SOURCE_NAME):
            print("[错误] 无法设置录制场景")
            return

        # 启动鼠标监听
        btn = self.config.get("mouse_button", "mouse5")
        mouse = MouseDetector(self.on_press, self.on_release, button=btn)
        mouse.start()

        print(f"\n[就绪] 按住 {btn} 录制鼠标下的窗口，松开停止")
        print("[提示] 按 Ctrl+C 退出\n")

        try:
            while True:
                time.sleep(0.5)
        except KeyboardInterrupt:
            print("\n[App] 退出中...")
            if self.obs.is_recording:
                self.obs.stop_recording()
            mouse.stop()
            print("[App] 已退出")


def main():
    config = load_config()
    app = OBSHotkeyApp(config)
    app.run()


if __name__ == "__main__":
    main()
