"""检查 OBS 场景文件中所有 window_capture 源的精确 window 值"""
import json, glob, os

path = glob.glob(os.path.join(os.environ['APPDATA'], 'obs-studio', 'basic', 'scenes', '*.json'))[0]
print(f"场景文件: {path}\n")

with open(path, 'r', encoding='utf-8') as f:
    d = json.load(f)

for s in d.get('sources', []):
    if s.get('id') == 'window_capture':
        w = s['settings'].get('window', '')
        print(f"源名: {s['name']}")
        print(f"window 原始值: {repr(w)}")
        print(f"window 显示:   {w}")
        # 分析格式
        parts = w.split(':')
        print(f"按 ':' 分割: {parts}")
        print()
