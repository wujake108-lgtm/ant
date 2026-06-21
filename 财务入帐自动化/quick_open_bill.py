#!/usr/bin/env python3
"""
飞扬动力 - 完整自动开单工具
使用 Windows API 控制鼠标和键盘

坐标和流程参数在 config.json 中维护，重新校准请运行 calibrate.py
"""

import os
import sys
import time
import ctypes
import re
import json
import pyperclip
import pyautogui
from pathlib import Path

try:
    import pygetwindow as gw
except ImportError:
    print("需要: pip install pygetwindow pyperclip")
    sys.exit(1)

EXE_PATH = r"D:\飞扬动力软件\Client\pxClient.exe"
WINDOW_KEYWORD = "飞扬动力"

CONFIG_PATH = Path(__file__).parent / "config.json"
MAPPING_PATH = Path(__file__).parent / "customer_mapping.json"

DEFAULT_COORDS = {
    "tab_business":   (370, 70),
    "menu_bill":      (290, 370),
    "field_customer": (215, 288),
    "field_date":     (1370, 216),
    "field_project":  (315, 540),
    "file_list":      (1050, 500),
    "btn_confirm":    (1580, 975),
}


def load_customer_mapping() -> dict:
    with open(MAPPING_PATH, encoding="utf-8") as f:
        return json.load(f).get("customer_mapping", {})


def load_coords() -> dict:
    if not CONFIG_PATH.exists():
        return dict(DEFAULT_COORDS)
    with open(CONFIG_PATH, encoding="utf-8") as f:
        cfg_coords = json.load(f).get("coords", {})
    merged = dict(DEFAULT_COORDS)
    for k, v in cfg_coords.items():
        if isinstance(v, (list, tuple)) and len(v) == 2:
            merged[k] = (int(v[0]), int(v[1]))
    return merged


CUSTOMER_MAPPING = load_customer_mapping()
COORDS = load_coords()

# ========== 已校准的绝对坐标 ==========
# 实际值在 config.json 的 coords 段，运行 calibrate.py 重新校准

pyautogui.FAILSAFE = True

user32 = ctypes.windll.user32
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004


def mouse_click(x, y, wait=1.5):
    """在指定绝对坐标点击鼠标（使用 pyautogui，正确处理 DPI 缩放）"""
    pyautogui.click(x, y)
    time.sleep(wait)


def mouse_dblclick(x, y, wait=1.5):
    """在指定绝对坐标双击鼠标"""
    pyautogui.doubleClick(x, y)
    time.sleep(wait)


def send_key(vk):
    """发送单个按键"""
    user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.05)
    user32.keybd_event(vk, 0, 2, 0)


VK_MAP = {
    '0': 0x30, '1': 0x31, '2': 0x32, '3': 0x33, '4': 0x34,
    '5': 0x35, '6': 0x36, '7': 0x37, '8': 0x38, '9': 0x39,
}


def type_digits(text):
    """逐字模拟键盘输入数字（用于不支持粘贴的日期字段）"""
    for ch in text:
        if ch in VK_MAP:
            send_key(VK_MAP[ch])
            time.sleep(0.08)
        else:
            send_key(VK_MAP['0'])  # fallback
            time.sleep(0.08)


def send_combo(mod_vk, key_vk):
    """发送组合键（Ctrl+X, Ctrl+A 等）"""
    user32.keybd_event(mod_vk, 0, 0, 0)
    time.sleep(0.05)
    user32.keybd_event(key_vk, 0, 0, 0)
    time.sleep(0.05)
    user32.keybd_event(key_vk, 0, 2, 0)
    time.sleep(0.05)
    user32.keybd_event(mod_vk, 0, 2, 0)


def paste_text(text):
    """通过剪贴板粘贴中文"""
    old = pyperclip.paste()
    pyperclip.copy(text)
    time.sleep(0.15)
    send_combo(0x11, 0x56)  # Ctrl+V
    time.sleep(0.15)
    pyperclip.copy(old)


def find_window():
    """查找飞扬动力窗口"""
    for w in gw.getAllWindows():
        t = w.title or ""
        if "飞扬" in t and w.visible:
            return w
    return None


def activate_window(hwnd):
    """激活窗口到前台"""
    user32.SetForegroundWindow(hwnd)
    user32.BringWindowToTop(hwnd)
    time.sleep(0.3)


def extract_date_from_path(path_str):
    """从文件路径提取日期，格式 YYYYMMDD
    支持: 2026-05-16、2026年5月16日 等常见格式
    """
    # 先尝试 YYYY-MM-DD 格式
    m = re.search(r'(\d{4})-(\d{1,2})-(\d{1,2})', path_str)
    if m:
        y, mo, d = m.group(1), m.group(2).zfill(2), m.group(3).zfill(2)
        return f"{y}{mo}{d}"
    # 再尝试 YYYY年M月D日
    m = re.search(r'(\d{4})年(\d{1,2})月(\d{1,2})日?', path_str)
    if m:
        y, mo, d = m.group(1), m.group(2).zfill(2), m.group(3).zfill(2)
        return f"{y}{mo}{d}"
    # 最后尝试 YYYY年M月（日可能在下级目录或文件名中）
    m = re.search(r'(\d{4})年(\d{1,2})月', path_str)
    if m:
        y, mo = m.group(1), m.group(2).zfill(2)
        # 只返回年月，日期补01
        return f"{y}{mo}01"
    return None


def mark_folder_as_processed(folder_path):
    """重命名文件夹，末尾加 '+' 标记已全部入账
    例: 海欣三角立牌 → 海欣三角立牌+
    已带 '+' 的跳过，避免重复处理
    """
    folder = Path(folder_path)
    if folder.name.endswith('+'):
        print(f"  文件夹已标记，跳过")
        return
    new_path = folder.with_name(folder.name + '+')
    try:
        folder.rename(new_path)
        print(f"  文件夹重命名: {folder.name} → {new_path.name}")
    except OSError as e:
        print(f"  重命名失败: {e}")


# ========== 运行日志 + 截图 + 保存判定 ==========
import logging
from datetime import datetime

LOGS_DIR = Path(__file__).parent / "logs"
_logger = logging.getLogger("auto_bill")
_run_dir: Path | None = None


def init_logging(folder_name: str) -> Path:
    """每次跑创建一个 logs/<时间戳>_<folder>/ 目录，里面放 run.log + 截图"""
    global _run_dir
    LOGS_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    safe_name = re.sub(r"[^\w一-鿿+\-]", "_", folder_name)[:40]
    _run_dir = LOGS_DIR / f"{stamp}_{safe_name}"
    _run_dir.mkdir(exist_ok=True)

    for h in list(_logger.handlers):
        _logger.removeHandler(h)
    fh = logging.FileHandler(_run_dir / "run.log", encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%H:%M:%S"))
    _logger.addHandler(fh)
    _logger.setLevel(logging.INFO)
    return _run_dir


def log(msg: str, level: str = "info"):
    if not _logger.handlers:
        return
    getattr(_logger, level)(msg)


def snapshot(tag: str):
    """抓全屏存到 _run_dir，返回 PIL.Image（顺便用于像素采样）"""
    if _run_dir is None:
        return None
    img = pyautogui.screenshot()
    path = _run_dir / f"{tag}.png"
    try:
        img.save(path)
        log(f"截图 → {path.name}")
    except Exception as e:
        log(f"截图失败: {e}", "error")
    return img


def sample_pixel_color(img, x: int, y: int, size: int = 6):
    """取以 (x,y) 为中心、边长 size 的方块平均 RGB"""
    if img is None:
        return None
    w, h = img.size
    x0 = max(0, x - size // 2)
    y0 = max(0, y - size // 2)
    x1 = min(w, x0 + size)
    y1 = min(h, y0 + size)
    r_sum = g_sum = b_sum = 0
    n = 0
    for px in range(x0, x1):
        for py in range(y0, y1):
            r, g, b = img.getpixel((px, py))[:3]
            r_sum += r
            g_sum += g
            b_sum += b
            n += 1
    if n == 0:
        return None
    return (r_sum // n, g_sum // n, b_sum // n)


def is_gray(rgb, threshold: int) -> bool:
    """R/G/B 三通道差值都 < threshold 视为灰色"""
    if rgb is None:
        return False
    r, g, b = rgb
    return max(r, g, b) - min(r, g, b) < threshold


def find_error_popup():
    """扫描可见的非飞扬主窗口，返回第一个标题含错误关键字的窗口"""
    for w in gw.getAllWindows():
        t = w.title or ""
        if w.visible and "飞扬" not in t:
            if any(kw in t for kw in ["错误", "失败", "提示", "Error"]):
                return w
    return None


def find_file_dialog_func():
    """查找文件选择器窗口"""
    for keyword in ["打开", "选择", "Open", "浏览"]:
        for w in gw.getAllWindows():
            if w.title and keyword in w.title and w.visible:
                return w
    return None


def auto_bill(folder_path: str = None, customer_override: str = None):
    """
    完整开单流程
    """
    print("\n=== 飞扬动力自动开单 ===\n")
    started_at = time.time()

    # ═══════════════════════════════════════
    # 步骤1: 确定客户和文件
    # ═══════════════════════════════════════
    if not folder_path:
        folder_path = input("请输入订单文件夹路径: ").strip()
    if not folder_path:
        print("未输入路径，退出")
        return

    # 用 Path 处理路径，兼容中文
    folder_obj = Path(folder_path.strip())
    folder = str(folder_obj)
    folder_name = folder_obj.name

    if not folder_obj.is_dir():
        print(f"  错误：路径不存在: {folder}")
        # 尝试列出 F:\2026年5月\2026-05-16\ 下的所有文件夹
        parent = folder_obj.parent
        if parent.is_dir():
            print(f"  上级目录内容: {list(parent.iterdir())}")
        return

    run_dir = init_logging(folder_name)
    log(f"开始: folder={folder}")

    # 匹配客户名称
    customer_name = customer_override
    if not customer_name:
        for abbrev, full in CUSTOMER_MAPPING.items():
            if abbrev in folder_name:
                customer_name = full
                break
        if not customer_name:
            print(f"  映射表中未找到，使用文件夹名: {folder_name}")
            customer_name = folder_name

    # 获取文件列表（用 Path.iterdir 替代 os.listdir，兼容中文）
    valid_ext = {".jpg", ".jpeg", ".png", ".pdf", ".cdr", ".ai", ".psd"}
    files = sorted(f.name for f in folder_obj.iterdir()
                   if f.is_file() and f.suffix.lower() in valid_ext)

    print(f"  文件夹: {folder_name}")
    print(f"  客户: {customer_name}")
    print(f"  文件: {len(files)} 个")
    if not files:
        print("  没有找到图片文件，退出")
        return
    for f in files[:5]:
        print(f"    - {f}")
    if len(files) > 5:
        print(f"    ... 还有 {len(files)-5} 个")

    # ═══════════════════════════════════════
    # 步骤2: 打开飞扬动力
    # ═══════════════════════════════════════
    win = find_window()
    if not win:
        print("\n  飞扬动力未运行，正在启动...")
        if not os.path.exists(EXE_PATH):
            print(f"  错误：找不到 {EXE_PATH}")
            return
        os.startfile(EXE_PATH)
        for _ in range(15):
            time.sleep(1)
            win = find_window()
            if win:
                break
        if not win:
            print("  启动超时")
            return

    print(f"\n  窗口: {win.title[:50]}")
    print(f"  位置: {win.left},{win.top}  大小: {win.width}x{win.height}")

    # 窗口最大化时坐标为屏幕绝对坐标，offset 清零
    # 先最大化窗口确保坐标基准一致
    if not win.isMaximized:
        print("\n  最大化窗口...")
        user32.ShowWindow(win._hWnd, 3)  # SW_MAXIMIZE
        time.sleep(0.5)

    offset_x = 0
    offset_y = 0

    print("\n[步骤1] 激活窗口")
    activate_window(win._hWnd)
    time.sleep(0.5)

    # ═══════════════════════════════════════
    # 步骤3: 点击业务处理
    # ═══════════════════════════════════════
    x, y = COORDS["tab_business"]
    print(f"[步骤2] 点击业务处理 ({x+offset_x}, {y+offset_y})")
    mouse_click(x + offset_x, y + offset_y)
    time.sleep(2.0)

    # ═══════════════════════════════════════
    # 步骤4: 点击加工制作单
    # ═══════════════════════════════════════
    x, y = COORDS["menu_bill"]
    print(f"[步骤3] 点击加工制作单 ({x+offset_x}, {y+offset_y})")
    mouse_click(x + offset_x, y + offset_y)
    time.sleep(1.5)

    # ═══════════════════════════════════════
    # 步骤5: 新建单据
    # ═══════════════════════════════════════
    print("[步骤4] 新建单据 (Ctrl+N)")
    send_combo(0x11, 0x4E)  # Ctrl+N
    time.sleep(1.5)

    # ═══════════════════════════════════════
    # 步骤6: 填写客户名称
    # ═══════════════════════════════════════
    x, y = COORDS["field_customer"]
    print(f"\n[步骤5] 填写客户名称: {customer_name}")
    print(f"  点击填写栏 ({x+offset_x}, {y+offset_y})")
    mouse_click(x + offset_x, y + offset_y)
    time.sleep(0.5)

    send_combo(0x11, 0x41)  # Ctrl+A 清空
    time.sleep(0.2)
    paste_text(customer_name)
    time.sleep(0.3)
    send_key(0x0D)  # Enter 确认
    time.sleep(1.0)
    print("  客户名称已填写")

    # ═══════════════════════════════════════
    # 步骤7: 填写日期（从文件路径提取）
    # ═══════════════════════════════════════
    date_str = extract_date_from_path(folder)
    if date_str:
        print(f"\n[步骤6] 填写日期: {date_str}")

        dx, dy = COORDS["field_date"]
        print(f"  单击时间选项 ({dx+offset_x}, {dy+offset_y})")
        mouse_click(dx + offset_x, dy + offset_y, wait=1.0)

        print("  全选 (Ctrl+A)...")
        send_combo(0x11, 0x41)
        time.sleep(0.5)

        print("  清空 (Delete)...")
        send_key(0x2E)
        time.sleep(0.5)

        print(f"  逐字输入日期: {date_str}")
        type_digits(date_str)
        time.sleep(0.5)
        print("  日期已填写")
    else:
        print(f"\n[步骤6] 警告：无法从路径提取日期，跳过")

    # ═══════════════════════════════════════
    # 步骤8: 单击激活项目栏 → 双击打开文件选择器
    # ═══════════════════════════════════════
    x, y = COORDS["field_project"]
    print(f"\n[步骤7] 单击 → 激活项目表格 ({x+offset_x}, {y+offset_y})")
    mouse_click(x + offset_x, y + offset_y, wait=1.0)

    print(f"  双击 → 打开文件选择器 ({x+offset_x}, {y+offset_y})")
    mouse_dblclick(x + offset_x, y + offset_y, wait=2.0)

    # 检查文件选择器
    file_dialog = find_file_dialog_func()
    if not file_dialog:
        print("  第一次双击未打开，尝试偏移坐标...")
        mouse_dblclick(x + offset_x + 30, y + offset_y + 20, wait=2.0)
        file_dialog = find_file_dialog_func()

    if file_dialog:
        print("  文件选择器已打开")
        user32.SetForegroundWindow(file_dialog._hWnd)
        time.sleep(0.5)

        print("  导航到文件夹...")
        send_combo(0x11, 0x4C)  # Ctrl+L
        time.sleep(0.5)
        paste_text(folder)
        time.sleep(0.3)
        send_key(0x0D)  # Enter
        time.sleep(1.5)

        # 粘贴路径后焦点在地址栏，用点击文件列表区域来转移焦点
        print("  点击文件列表区域，转移焦点...")
        fx, fy = COORDS["file_list"]
        pyautogui.click(fx, fy)
        time.sleep(0.5)

        print("  全选文件...")
        send_combo(0x11, 0x41)  # Ctrl+A
        time.sleep(0.3)

        print("  确认选择 (Enter)...")
        send_key(0x0D)
        time.sleep(15.0)  # 文件选择器关闭后，飞扬动力需要分析导入
        print(f"  已选择 {len(files)} 个文件，等待分析...")
    else:
        print("  未检测到文件选择器，请手动：单击激活项目行 → 双击打开 → 选择文件")
        input("  完成后按回车继续...")

    # ═══════════════════════════════════════
    # 步骤9: 等待分析 + 保存
    # ═══════════════════════════════════════
    print("\n[步骤8] 等待分析并保存")
    log("步骤8: 等待分析并保存 开始")

    # 读保存图标配置
    icon_save = COORDS.get("icon_save")
    save_cfg = {}
    try:
        with open(CONFIG_PATH, encoding="utf-8") as _f:
            save_cfg = json.load(_f).get("save_icon", {})
    except Exception:
        pass
    gray_threshold = save_cfg.get("gray_threshold", 25)
    sample_size = save_cfg.get("sample_size", 6)

    icon_before_rgb = None
    if icon_save:
        img_before = pyautogui.screenshot()
        icon_before_rgb = sample_pixel_color(img_before, icon_save[0], icon_save[1], sample_size)
        log(f"保存图标基准色 @ ({icon_save[0]},{icon_save[1]}): {icon_before_rgb}")

    save_ok = False
    attempts_used = 0
    for attempt in range(1, 6):
        attempts_used = attempt
        print(f"\n  -- 第 {attempt} 次尝试 --")
        log(f"第 {attempt} 次保存尝试")

        # 等待 10 秒
        print("  等待分析 (10秒)...")
        for s in range(10, 0, -1):
            if s % 10 == 0 or s <= 5:
                print(f"    {s}s", end=" ", flush=True)
            time.sleep(1)
        print()

        # 点击确认
        cx, cy = COORDS["btn_confirm"]
        print(f"  点击确认 ({cx+offset_x}, {cy+offset_y})...")
        mouse_click(cx + offset_x, cy + offset_y)
        time.sleep(0.5)

        # 等待 15 秒
        print("  等待处理 (15秒)...")
        for s in range(15, 0, -1):
            if s % 5 == 0:
                print(f"    {s}s", end=" ", flush=True)
            time.sleep(1)
        print()

        # Ctrl+S 保存
        print("  保存 (Ctrl+S)...")
        send_combo(0x11, 0x53)
        time.sleep(1.5)

        # 判定 1: 错误弹窗
        popup = find_error_popup()
        if popup:
            print(f"  发现错误弹窗: {popup.title}")
            log(f"错误弹窗: {popup.title}", "error")
            snapshot(f"retry_{attempt}_popup")
            send_key(0x1B)
            time.sleep(0.5)
            continue

        # 判定 2: 保存图标变灰（配置了 icon_save 才用）
        # 飞扬动力的保存图标"未保存=紫色软盘"、"已保存=浅灰软盘"
        # 判定标准：保存前不是灰色 + 保存后是灰色 → 成功
        if icon_save and icon_before_rgb:
            img_after = pyautogui.screenshot()
            icon_after_rgb = sample_pixel_color(img_after, icon_save[0], icon_save[1], sample_size)
            log(f"保存图标当前色: {icon_after_rgb}")
            before_is_gray = is_gray(icon_before_rgb, gray_threshold)
            after_is_gray = is_gray(icon_after_rgb, gray_threshold)
            if (not before_is_gray) and after_is_gray:
                print(f"  [OK] 保存图标已变灰，保存成功")
                log(f"保存成功（图标由彩变灰: {icon_before_rgb} → {icon_after_rgb}）")
                save_ok = True
                break
            else:
                print(f"  保存图标未由彩变灰，可能未保存成功")
                log(f"图标判定失败 before_gray={before_is_gray} after_gray={after_is_gray}", "warning")
                snapshot(f"retry_{attempt}_noicon")
                continue

        # 没配置 icon_save → 退回旧逻辑：没弹窗就当成功
        print("  [OK] 无错误弹窗，保存成功（未启用图标判定）")
        log("保存成功（仅弹窗扫描，未启用图标判定）")
        save_ok = True
        break

    if not save_ok:
        snapshot("final_fail")
        print("  5次重试后仍未成功，请手动处理")
        log("5 次重试仍未成功", "error")
        elapsed = int(time.time() - started_at)
        print(f"\n  耗时 {elapsed}s | 重试 {attempts_used} 次 | 日志 {run_dir}")
        log(f"FAIL elapsed={elapsed}s retries={attempts_used}", "error")
        return  # 保存失败，不执行文件标记

    # ═══════════════════════════════════════
    # 步骤10: 标记文件（重命名加 + 号）
    # ═══════════════════════════════════════
    print(f"\n[步骤9] 标记已入账文件...")
    mark_folder_as_processed(folder)

    # ═══════════════════════════════════════
    # 步骤11: 退出
    # ═══════════════════════════════════════
    print("\n[步骤10] 退出单据 (Esc)")
    send_key(0x1B)
    time.sleep(0.5)

    print("\n" + "="*50)
    print("  [OK] 开单完成！")
    print("="*50)
    elapsed = int(time.time() - started_at)
    print(f"  耗时 {elapsed}s | 重试 {attempts_used} 次 | 日志 {run_dir}")
    log(f"OK elapsed={elapsed}s retries={attempts_used}")


if __name__ == "__main__":
    folder_path = None
    customer = None

    for i, arg in enumerate(sys.argv[1:]):
        if arg == "--folder" and i + 2 < len(sys.argv):
            folder_path = sys.argv[i + 2]
        elif arg == "--customer" and i + 2 < len(sys.argv):
            customer = sys.argv[i + 2]
        elif not arg.startswith("--"):
            folder_path = arg

    try:
        auto_bill(folder_path, customer)
    except KeyboardInterrupt:
        print("\n已取消")
    except Exception as e:
        print(f"\n出错: {e}")
        import traceback
        traceback.print_exc()
    finally:
        if sys.stdin.isatty():
            input("\n按回车退出...")
