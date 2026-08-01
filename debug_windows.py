"""诊断：列出所有可见窗口，对比检测逻辑"""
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


def _title(hwnd):
    length = user32.GetWindowTextLengthW(hwnd)
    if length == 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def _class(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def _exe(hwnd):
    pid = ctypes.wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value == 0:
        return ""
    process = kernel32.OpenProcess(0x0410, False, pid.value)
    if not process:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(260)
        psapi.GetModuleBaseNameW(process, None, buf, 260)
        return buf.value
    finally:
        kernel32.CloseHandle(process)


# 1. List all visible Qoder CN windows
print("=== 所有可见的 QoderCN.exe 窗口 ===")
results = []

@ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM)
def enum_cb(hwnd, lp):
    if user32.IsWindowVisible(hwnd):
        exe = _exe(hwnd)
        if "Qoder" in exe or "qoder" in exe:
            title = _title(hwnd)
            cls = _class(hwnd)
            results.append((hwnd, title, cls, exe))
    return True

user32.EnumWindows(enum_cb, 0)
for hwnd, title, cls, exe in results:
    print(f"  HWND={hwnd}  CLASS={cls}  EXE={exe}")
    print(f"    TITLE={title}")
    print(f"    OBS格式: {title}]:{cls}:{exe}")
    print()

# 2. What our get_window_at_cursor detects
print("=== 当前鼠标位置检测 ===")
from window_detector import get_window_at_cursor
hwnd, title, cls, exe = get_window_at_cursor()
print(f"  HWND={hwnd}  CLASS={cls}  EXE={exe}")
print(f"  TITLE={title}")
print(f"  OBS格式: {title}]:{cls}:{exe}")

# 3. Also check the parent chain
print("\n=== 父链遍历 ===")
x, y = POINT(), POINT()
user32.GetCursorPos(ctypes.byref(x))
pt = POINT(x.x, x.y)
hwnd_raw = user32.WindowFromPoint(pt)
if hwnd_raw:
    cur = hwnd_raw
    depth = 0
    while cur:
        parent = user32.GetParent(cur)
        vis = user32.IsWindowVisible(cur)
        title_c = _title(cur)
        cls_c = _class(cur)
        exe_c = _exe(cur)
        print(f"  [{depth}] HWND={cur} PARENT={parent} VIS={vis} CLASS={cls_c} EXE={exe_c}")
        print(f"       TITLE={title_c}")
        cur = parent
        depth += 1
