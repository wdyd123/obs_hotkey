"""诊断脚本：检测鼠标下的窗口层级信息"""
import ctypes
import ctypes.wintypes
import time

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
psapi = ctypes.windll.psapi


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def get_title(h):
    l = user32.GetWindowTextLengthW(h)
    if l == 0:
        return "(no title)"
    b = ctypes.create_unicode_buffer(l + 1)
    user32.GetWindowTextW(h, b, l + 1)
    return b.value


def get_cls(h):
    b = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(h, b, 256)
    return b.value


def get_exe(h):
    pid = ctypes.wintypes.DWORD()
    user32.GetWindowThreadProcessId(h, ctypes.byref(pid))
    if not pid.value:
        return "?"
    p = kernel32.OpenProcess(0x0410, False, pid.value)
    if not p:
        return f"(pid={pid.value}, denied)"
    try:
        b = ctypes.create_unicode_buffer(260)
        psapi.GetModuleBaseNameW(p, None, b, 260)
        return b.value
    finally:
        kernel32.CloseHandle(p)


print("移动鼠标到目标窗口上，观察输出 (Ctrl+C 退出)")
print("---")
last = None
while True:
    pt = POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    hwnd = user32.WindowFromPoint(pt)
    if hwnd != last:
        last = hwnd
        root = user32.GetAncestor(hwnd, 2) if hwnd else 0

        # walk parent chain
        chain = []
        cur = hwnd
        for _ in range(10):
            if not cur:
                break
            chain.append(f"{get_title(cur)}|{get_cls(cur)}|{get_exe(cur)}")
            par = user32.GetParent(cur)
            if not par:
                break
            cur = par

        fg = user32.GetForegroundWindow()
        print(f"HWND={hwnd}  Root={root}")
        print(f"  Chain ({len(chain)} levels):")
        for i, c in enumerate(chain):
            print(f"    [{i}] {c}")
        print(f"  Foreground: {fg} title={get_title(fg)!r} cls={get_cls(fg)}")
        print()
    time.sleep(0.15)
