"""
window_detector.py
使用 Win32 API 检测鼠标当前所在的窗口
"""
import ctypes
import ctypes.wintypes

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
psapi = ctypes.windll.psapi

user32.WindowFromPoint.restype = ctypes.wintypes.HWND
user32.GetWindowThreadProcessId.restype = ctypes.wintypes.DWORD
user32.GetWindowThreadProcessId.argtypes = [
    ctypes.wintypes.HWND,
    ctypes.POINTER(ctypes.wintypes.DWORD),
]


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def get_cursor_pos():
    """获取当前鼠标屏幕坐标"""
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def get_window_at_cursor():
    """
    获取鼠标指针下方的最佳顶层窗口（与 OBS 的 EnumWindows 检测方式一致）
    返回: (hwnd, title, class_name, exe_name)
    """
    x, y = get_cursor_pos()
    pt = POINT(x, y)
    hwnd = user32.WindowFromPoint(pt)

    # 全屏游戏回退：WindowFromPoint 可能返回 NULL，使用前台窗口
    if not hwnd:
        fg = user32.GetForegroundWindow()
        if fg:
            hwnd = fg
        else:
            return None, None, None, None

    # 使用 GetAncestor(GA_ROOTOWNER=3) 获取真正的顶层窗口
    # GA_ROOTOWNER 会一直向上找到没有 owner 的顶层窗口
    # 这与 OBS 的 EnumWindows 检测方式一致
    root = user32.GetAncestor(hwnd, 3)  # GA_ROOTOWNER = 3
    if root and root != hwnd:
        # 确保根窗口是可见的且有标题
        if user32.IsWindowVisible(root) and _get_window_title(root):
            hwnd = root
        else:
            # 回退：手动向上遍历父链，找最高的有标题祖先
            best = hwnd
            cur = hwnd
            while True:
                parent = user32.GetParent(cur)
                if not parent:
                    break
                if not user32.IsWindowVisible(parent):
                    break
                title = _get_window_title(parent)
                if title:
                    best = parent
                    cur = parent
                else:
                    break
            hwnd = best

    title = _get_window_title(hwnd)
    class_name = _get_window_class(hwnd)
    exe = _get_window_exe(hwnd)
    return hwnd, title, class_name, exe


def _get_window_title(hwnd):
    """获取窗口标题"""
    length = user32.GetWindowTextLengthW(hwnd)
    if length == 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def _get_window_exe(hwnd):
    """获取窗口所属进程的可执行文件名（权限不足时返回空字符串）"""
    pid = ctypes.wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value == 0:
        return ""
    process = kernel32.OpenProcess(0x0410, False, pid.value)
    if not process:
        return ""  # 权限不足，返回空
    try:
        buf = ctypes.create_unicode_buffer(260)
        psapi.GetModuleBaseNameW(process, None, buf, 260)
        return buf.value
    finally:
        kernel32.CloseHandle(process)


def _get_window_class(hwnd):
    """获取窗口类名"""
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def list_visible_windows():
    """列出所有可见的带标题窗口（调试用）"""
    results = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
    def enum_callback(hwnd, lparam):
        if user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd) > 0:
            title = _get_window_title(hwnd)
            exe = _get_window_exe(hwnd)
            results.append((hwnd, title, exe))
        return True

    user32.EnumWindows(enum_callback, 0)
    return results


if __name__ == "__main__":
    print("当前鼠标下的窗口（按 Ctrl+C 退出）：")
    try:
        import time

        last_hwnd = None
        while True:
            hwnd, title, cls, exe = get_window_at_cursor()
            if hwnd != last_hwnd:
                last_hwnd = hwnd
                print(f"  HWND={hwnd}  CLASS={cls}  EXE={exe}  TITLE={title}")
            time.sleep(0.2)
    except KeyboardInterrupt:
        pass
