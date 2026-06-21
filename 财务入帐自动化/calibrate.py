#!/usr/bin/env python3
"""
飞扬动力 - 坐标批量校准工具

依次走完 config.json 的 coords 段每个点：
  鼠标移过去 → 你看是否对中 →
    y = 对的，下一个
    n = 不对，输入新坐标（PS 测的绝对像素）
    s = 跳过这个点，保持原值
    q = 立即结束，已确认的写回 config.json

结束后写回 config.json，并生成 config.json.bak 备份。
"""

import json
import time
import ctypes
import shutil
import sys
from pathlib import Path

try:
    import pygetwindow as gw  # noqa: F401  仅用于确认环境
except ImportError:
    print("需要: pip install pygetwindow")
    sys.exit(1)

user32 = ctypes.windll.user32
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004

CONFIG_PATH = Path(__file__).parent / "config.json"

LABELS = {
    "tab_business":   "业务处理标签（顶部）",
    "menu_bill":      "加工制作单（左侧菜单）",
    "field_customer": "客户名称栏",
    "field_date":     "时间选项字段",
    "field_project":  "项目名称列（双击打开文件选择器）",
    "file_list":      "文件选择器内的文件列表区域",
    "btn_confirm":    "确认按钮（右下角）",
    "icon_save":      "保存图标（成功后变灰，用于判定保存结果）",
}


def move_and_click(x, y):
    user32.SetCursorPos(x, y)
    time.sleep(0.1)
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN | MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)
    time.sleep(0.3)


def ask_new_coord(name):
    while True:
        raw = input(f"    输入 {name} 正确坐标，格式 X,Y（PS 绝对像素）: ").strip()
        parts = [p.strip() for p in raw.replace(" ", "").split(",")]
        if len(parts) == 2 and all(p.lstrip("-").isdigit() for p in parts):
            return int(parts[0]), int(parts[1])
        print("    格式不对，请用 X,Y 例如 1370,216")


def main():
    if not CONFIG_PATH.exists():
        print(f"找不到 {CONFIG_PATH}")
        sys.exit(1)

    with open(CONFIG_PATH, encoding="utf-8") as f:
        config = json.load(f)

    coords = config.get("coords", {})
    if not coords:
        print("config.json 里 coords 段为空，先在 quick_open_bill.py DEFAULT_COORDS 复制初始值过来")
        sys.exit(1)

    print("=== 飞扬动力 · 坐标批量校准 ===\n")
    print("请先确保：")
    print("  1. 飞扬动力已打开并登录")
    print("  2. 已新建一张加工制作单（让所有控件可见）")
    print("  3. 窗口最大化在最前面")
    print("  4. 文件选择器打开后才能校 file_list，可以提前手动开一个或跳过\n")
    input("准备好后按回车开始...")

    updated = dict(coords)
    changed_keys = []

    keys = list(coords.keys())
    for idx, key in enumerate(keys, 1):
        old = coords[key]
        label = LABELS.get(key, key)
        print(f"\n[{idx}/{len(keys)}] {key} — {label}")
        print(f"  当前: ({old[0]}, {old[1]})")
        input("  按回车移动鼠标并点击...")
        move_and_click(int(old[0]), int(old[1]))

        while True:
            ans = input("  对吗? [y=对 / n=不对要改 / s=跳过 / q=立即结束并保存]: ").strip().lower()
            if ans in ("y", "n", "s", "q", ""):
                break
        if ans in ("y", ""):
            print("  ✓ 保持原值")
        elif ans == "n":
            new_x, new_y = ask_new_coord(key)
            updated[key] = [new_x, new_y]
            changed_keys.append(key)
            print(f"  ✓ 已更新为 ({new_x}, {new_y})")
        elif ans == "s":
            print("  - 跳过")
        elif ans == "q":
            print("  ! 提前结束")
            break

    if not changed_keys:
        print("\n没有改动，不写文件。")
        return

    backup = CONFIG_PATH.with_suffix(".json.bak")
    shutil.copy2(CONFIG_PATH, backup)
    config["coords"] = updated
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(f"\n已更新 {len(changed_keys)} 个坐标 → {CONFIG_PATH.name}")
    for k in changed_keys:
        print(f"  {k}: {coords[k]} → {updated[k]}")
    print(f"备份: {backup.name}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n已取消，未写入文件")
    except Exception as e:
        print(f"\n出错: {e}")
        import traceback
        traceback.print_exc()
