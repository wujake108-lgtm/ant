#!/usr/bin/env python3
"""
飞扬动力 · 财务自动开单工具 (严格按 PDF 步骤)

软件信息：
  可执行文件: D:/飞扬动力软件/Client/pxClient.exe
  技术栈: Delphi + DevExpress UI 框架
  服务器: 43.142.31.115:7798
  用户: 伍伟林

工作流程（对应 PDF 7 步）：
1. 输入文件夹路径 → 提取客户名称 → 映射全称
2. 启动 pxClient.exe → 等待登录弹窗
3. 点击「登录」按钮
4. Ctrl+N 新建加工制作单（或菜单导航）
5. 填写客户名称 → Enter 确认
6. 双击项目栏 → 文件选择器 → 全选文件 → 确认
7. 等待40秒 → 确认 → 等待15秒 → Ctrl+S保存 → 验证 → 循环直到成功 → Esc退出
"""

import os
import json
import time
import sys
import subprocess
import traceback
import ctypes
from pathlib import Path

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.prompt import Prompt, Confirm
except ImportError:
    print("需要安装 rich 库: pip install rich")
    sys.exit(1)

try:
    import pyautogui
    pyautogui.FAILSAFE = True
    HAS_PYAUTOGUI = True
except ImportError:
    HAS_PYAUTOGUI = False

try:
    import pygetwindow as gw
    HAS_PYGETWINDOW = True
except ImportError:
    HAS_PYGETWINDOW = False

try:
    import pyperclip
    HAS_PYPERCLIP = True
except ImportError:
    HAS_PYPERCLIP = False

console = Console()

# ─ 路径配置 ──────────────────────────────────────────
SCRIPT_DIR = Path(__file__).parent
CONFIG_PATH = SCRIPT_DIR / "config.json"
MAPPING_PATH = SCRIPT_DIR / "customer_mapping.json"
SCREENSHOT_DIR = SCRIPT_DIR / "screenshots"
FEIYANG_EXE_PATHS = [
    r"D:\飞扬动力软件\Client\pxClient.exe",
    r"D:\Program Files\飞扬动力\Client\pxClient.exe",
]

WINDOW_TITLE_MAIN = "飞扬动力广告公司管理软件"

# Windows API constants
SW_RESTORE = 9


# ══════════════════════════════════════════════════════
#  配置加载
# ══════════════════════════════════════════════════════
def load_config() -> dict:
    config = {}
    for path in [CONFIG_PATH, MAPPING_PATH]:
        if path.exists():
            try:
                with open(path, encoding="utf-8") as f:
                    _deep_merge(config, json.load(f))
            except Exception:
                pass
    config.setdefault("customer_mapping", {})
    return config


def _deep_merge(base: dict, override: dict):
    for key, value in override.items():
        if key in base and isinstance(base[key], dict) and isinstance(value, dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value


# ══════════════════════════════════════════════════════
#  工具函数
# ══════════════════════════════════════════════════════
def paste_text(text: str):
    """通过剪贴板粘贴文本（支持中文）"""
    if not HAS_PYPERCLIP:
        pyautogui.write(text, interval=0.05)
        return
    old = pyperclip.paste()
    pyperclip.copy(text)
    time.sleep(0.15)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.15)
    pyperclip.copy(old)


def find_feiyang_window():
    """查找飞扬动力主窗口（优先可见的）"""
    if not HAS_PYGETWINDOW:
        return None
    best = None
    for w in gw.getAllWindows():
        t = w.title or ""
        if "飞扬" in t:
            if w.visible:
                return w  # 优先返回可见窗口
            if best is None:
                best = w
    return best


def focus_feiyang():
    """将飞扬动力窗口置顶并获得键盘焦点"""
    win = find_feiyang_window()
    if not win:
        console.print("[red] 未找到飞扬动力窗口[/red]")
        return False

    try:
        # 1. Restore if minimized
        if not win.visible:
            win.restore()
            time.sleep(0.5)

        # 2. Activate via pygetwindow
        win.activate()
        time.sleep(0.3)

        # 3. Force to foreground via Win32 API
        ctypes.windll.user32.SetForegroundWindow(win._hWnd)
        ctypes.windll.user32.BringWindowToTop(win._hWnd)
        time.sleep(0.3)

        # 4. Click window center to ensure keyboard focus
        cx = (win.left + win.right) // 2
        cy = (win.top + 50)  # Click near top of window (menu area)
        pyautogui.click(cx, cy)
        time.sleep(0.5)

        console.print(f"[green][OK] 窗口已激活: {win.title[:50]}[/green]")
        return True
    except Exception as e:
        console.print(f"    [dim]窗口激活异常: {e}[/dim]")
        return False


def send_keys(keys_str: str, delay: float = 0.1):
    """发送按键序列"""
    pyautogui.write(keys_str, interval=delay)


def press_key(key: str):
    """按单个键"""
    pyautogui.press(key)
    time.sleep(0.2)


def hotkey(*keys):
    """发送组合键"""
    pyautogui.hotkey(*keys)
    time.sleep(0.3)


def safe_input(prompt: str = ""):
    """安全读取输入，处理 EOF"""
    try:
        return input(prompt)
    except (EOFError, KeyboardInterrupt):
        return ""


# ══════════════════════════════════════════════════════
#  步骤1：文件夹扫描 + 客户名称映射
# ══════════════════════════════════════════════════════
def scan_folder(folder_path: str, config: dict):
    """扫描文件夹，返回 (客户全称, 文件列表, 文件夹名)"""
    folder = Path(folder_path)
    if not folder.is_dir():
        console.print(f"[red] 文件夹不存在: {folder_path}[/red]")
        return None, [], ""

    folder_name = folder.name
    mapping = config.get("customer_mapping", {})

    customer_full = ""
    customer_abbrev = folder_name
    for abbrev, full in mapping.items():
        if abbrev in folder_name:
            customer_abbrev = abbrev
            customer_full = full
            break

    if not customer_full:
        console.print(f"[yellow][!] 映射表中未找到「{folder_name}」，使用文件夹名作为客户名称[/yellow]")
        customer_full = folder_name

    valid_ext = {".jpg", ".jpeg", ".png", ".pdf", ".cdr", ".ai", ".psd"}
    files = sorted(str(f) for f in folder.iterdir() if f.is_file() and f.suffix.lower() in valid_ext)

    console.print(f"\n[bold cyan][DIR] {folder_name}[/bold cyan]")
    console.print(f"   客户: {customer_abbrev} -> [green]{customer_full}[/green]")
    console.print(f"   文件: {len(files)} 个")

    return customer_full, files, folder_name


# ══════════════════════════════════════════════════════
#  步骤2：启动飞扬动力
# ══════════════════════════════════════════════════════
def find_exe() -> str | None:
    for path in FEIYANG_EXE_PATHS:
        if Path(path).exists():
            return path
    return None


def launch_feiyang() -> bool:
    """启动或激活飞扬动力"""
    if find_feiyang_window():
        console.print("[green][OK] 已找到运行中的飞扬动力[/green]")
        return focus_feiyang()

    exe = find_exe()
    if not exe:
        console.print("[red][ERR] 未找到飞扬动力程序[/red]")
        console.print("[yellow]请手动启动后按回车...[/yellow]")
        safe_input()
        return find_feiyang_window() is not None

    console.print(f"[dim]正在启动: {exe}[/dim]")
    subprocess.Popen([exe], cwd=os.path.dirname(exe))

    for i in range(30):
        time.sleep(1)
        if find_feiyang_window():
            console.print("[green][OK] 飞扬动力已启动[/green]")
            return focus_feiyang()
        if i % 5 == 0:
            console.print(f"    [dim]等待中... {i}s[/dim]")

    console.print("[red][ERR] 启动超时[/red]")
    return False


# ══════════════════════════════════════════════════════
#  步骤3：登录
# ══════════════════════════════════════════════════════
def do_login():
    """点击登录按钮"""
    console.print("\n[bold]-- 步骤3: 登录 --[/bold]")
    console.print("[yellow]请手动点击「登录」按钮，然后按回车继续[/yellow]")
    safe_input()
    time.sleep(1)
    return True


# ══════════════════════════════════════════════════════
#  步骤4：新建加工制作单
# ══════════════════════════════════════════════════════
def new_bill() -> bool:
    """新建加工制作单"""
    console.print("\n[bold]-- 步骤4: 新建加工制作单 --[/bold]")

    # 确保窗口有焦点
    if not focus_feiyang():
        console.print("[yellow]请确保飞扬动力窗口在最前面，然后按回车[/yellow]")
        safe_input()
        time.sleep(0.5)

    # 全部用鼠标点击，不用快捷键
    win = find_feiyang_window()
    if win:
        # quick_open_bill.py 已验证坐标（窗口默认位置时）:
        #   业务处理: (800, 100)
        #   加工制作单: (200, 320)
        biz_x = win.left + 800
        biz_y = win.top + 100
        console.print(f"[dim]点击「业务处理」标签 ({biz_x}, {biz_y})...[/dim]")
        pyautogui.click(biz_x, biz_y)
        time.sleep(1.5)

        menu_x = win.left + 200
        menu_y = win.top + 320
        console.print(f"[dim]点击「加工制作单」({menu_x}, {menu_y})...[/dim]")
        pyautogui.click(menu_x, menu_y)
        time.sleep(2.0)

        # 点击工具栏「新增」按钮（一般在左上角）
        new_x = win.left + 100
        new_y = win.top + 160
        console.print(f"[dim]点击「新增」({new_x}, {new_y})...[/dim]")
        pyautogui.click(new_x, new_y)
        time.sleep(2.0)
    else:
        console.print("[yellow]未获取到窗口坐标，请手动点击「业务处理」->「加工制作单」->「新增」[/yellow]")

    console.print("[dim]如未自动新建，请手动操作后按回车...[/dim]")
    safe_input()
    time.sleep(1)
    return True


# ══════════════════════════════════════════════════════
#  步骤5：填写客户名称
# ══════════════════════════════════════════════════════
def fill_customer(customer_name: str):
    """填写客户名称（鼠标点击定位，不用快捷键）"""
    console.print(f"\n[bold]-- 步骤5: 填写客户「{customer_name}」--[/bold]")

    if not focus_feiyang():
        return

    win = find_feiyang_window()
    if win:
        # 鼠标点击客户名称填写栏（quick_open_bill.py 已验证坐标）
        field_x = win.left + 720
        field_y = win.top + 255
        console.print(f"[dim]点击客户名称栏 ({field_x}, {field_y})...[/dim]")
        pyautogui.click(field_x, field_y)
        time.sleep(0.5)

        # 三击选中已有文本（比 Ctrl+A 更通用）
        pyautogui.tripleClick(field_x, field_y)
        time.sleep(0.3)
    else:
        # 默认焦点可能已经在客户名称栏
        console.print("[dim]单击客户名称栏（默认焦点）...[/dim]")
        pyautogui.click()
        time.sleep(0.3)

    # 粘贴客户名称
    paste_text(customer_name)
    time.sleep(0.3)

    # Enter 确认（触发客户信息加载）
    console.print("[dim]Enter 确认...[/dim]")
    press_key("enter")
    time.sleep(1)

    console.print(f"[green][OK] 客户名称已填写[/green]")


# ══════════════════════════════════════════════════════
#  步骤6：文件选择器 → 选择文件
# ══════════════════════════════════════════════════════
def select_files(files: list, folder_path: str):
    """单击激活项目表格 → 双击打开文件选择器 → 全选 → 确认

    单击是为了激活/选中项目输入框
    双击是进入下一步（打开文件选择器）
    全部用鼠标操作，不用Tab/快捷键
    """
    console.print(f"\n[bold]-- 步骤6: 选择文件 ({len(files)} 个) --[/bold]")

    if not focus_feiyang():
        return

    win = find_feiyang_window()
    if not win:
        console.print("[red] 未找到飞扬动力窗口，跳过自动选择[/red]")
        console.print("[yellow]请手动完成文件选择后按回车...[/yellow]")
        safe_input()
        return True

    # 鼠标点击项目表格区域（quick_open_bill.py 已验证坐标）
    grid_x = win.left + 200
    grid_y = win.top + 435
    console.print(f"[dim]项目表格坐标: ({grid_x}, {grid_y})[/dim]")

    # 第一步：单击 → 激活选项（选中项目行/输入框）
    console.print("[bold]单击 → 激活项目表格...[/bold]")
    pyautogui.click(grid_x, grid_y)
    time.sleep(0.5)

    # 第二步：双击 → 打开文件选择器
    console.print("[bold]双击 → 打开文件选择器...[/bold]")
    pyautogui.doubleClick(grid_x, grid_y)
    time.sleep(2.0)

    # 如果没打开，偏移重试
    file_dialog = find_file_dialog()
    if not file_dialog:
        console.print("[yellow]第一次双击未打开，偏移重试...[/yellow]")
        pyautogui.doubleClick(grid_x + 30, grid_y + 20)
        time.sleep(2.0)
        file_dialog = find_file_dialog()

    if file_dialog:
        console.print("[green][OK] 文件选择器已打开[/green]")
        return handle_file_dialog(file_dialog, files, folder_path)
    else:
        console.print("[yellow] 自动打开文件选择器失败[/yellow]")
        console.print("[yellow]请手动：单击项目行选中 → 双击打开 → 选择文件 → 点击打开[/yellow]")
        console.print("[dim]完成后按回车继续...[/dim]")
        safe_input()

    return True


def find_file_dialog():
    """查找文件选择器窗口"""
    for keyword in ["打开", "选择", "Open", "浏览"]:
        for w in gw.getAllWindows():
            if w.title and keyword in w.title and w.visible:
                return w
    return None


def handle_file_dialog(file_dialog, files, folder_path):
    """处理文件选择器：导航到文件夹 → 全选 → 确认"""
    try:
        file_dialog.activate()
        time.sleep(0.3)
        ctypes.windll.user32.SetForegroundWindow(file_dialog._hWnd)
    except Exception:
        pass
    time.sleep(0.5)

    # Ctrl+L 定位地址栏
    console.print("[dim]导航到文件夹...[/dim]")
    hotkey("ctrl", "l")
    time.sleep(0.5)
    paste_text(folder_path)
    time.sleep(0.3)
    press_key("enter")
    time.sleep(1.5)

    # 重要：点击文件列表空白区域，让焦点从地址栏移到文件列表
    # 否则 Ctrl+A 会全选地址栏内容而不是文件
    console.print("[dim]点击文件列表区域...[/dim]")
    list_x = file_dialog.left + int((file_dialog.right - file_dialog.left) * 0.3)
    list_y = file_dialog.top + int((file_dialog.bottom - file_dialog.top) * 0.5)
    pyautogui.click(list_x, list_y)
    time.sleep(0.5)

    # 全选
    console.print("[dim]全选文件...[/dim]")
    hotkey("ctrl", "a")
    time.sleep(0.3)

    # 确认
    console.print("[dim]确认选择...[/dim]")
    press_key("enter")
    time.sleep(2)

    console.print(f"[green][OK] 已选择 {len(files)} 个文件[/green]")
    return True


# ══════════════════════════════════════════════════════
#  步骤7：等待分析 → 确认 → 保存
# ══════════════════════════════════════════════════════
def process_and_save() -> bool:
    """等待分析 → 确认 → 保存 → 验证 → 循环"""
    console.print(f"\n[bold]-- 步骤7: 处理并保存 --[/bold]")

    max_retries = 5

    for attempt in range(1, max_retries + 1):
        console.print(f"\n  [cyan]== 第 {attempt}/{max_retries} 次尝试 ==")

        # 第一次等待 40 秒
        console.print("  [dim] 等待分析文件 (40秒)...[/dim]")
        for s in range(40, 0, -1):
            if s % 10 == 0 or s <= 5:
                console.print(f"    [dim]  {s}s[/dim]", end="")
            time.sleep(1)
        console.print()

        # 鼠标点击「确认」按钮（PS 定位: X=560, Y=345 相对窗口）
        console.print("  [dim]点击「确认」按钮...[/dim]")
        if not focus_feiyang():
            console.print("[yellow]请确保飞扬动力窗口在最前面[/yellow]")
        win = find_feiyang_window()
        if win:
            confirm_x = win.left + 560
            confirm_y = win.top + 345
            pyautogui.click(confirm_x, confirm_y)
        else:
            press_key("enter")
        time.sleep(0.5)

        # 第二次等待 15 秒
        console.print("  [dim] 等待处理 (15秒)...[/dim]")
        for s in range(15, 0, -1):
            if s % 5 == 0:
                console.print(f"    [dim]  {s}s[/dim]", end="")
            time.sleep(1)
        console.print()

        # Ctrl+S 保存
        console.print("  [dim]Ctrl+S 保存...[/dim]")
        hotkey("ctrl", "s")
        time.sleep(1.5)

        # 验证
        if verify_saved():
            console.print(f"\n  [bold green][OK] 保存成功![/bold green]")
            return True

        console.print(f"  [yellow][!] 第 {attempt} 次未成功，准备重试...[/yellow]")
        time.sleep(2)

    console.print(f"\n  [red][ERR] {max_retries} 次重试后仍未成功[/red]")
    return False


def verify_saved() -> bool:
    """验证是否保存成功"""
    time.sleep(1)
    for keyword in ["错误", "失败", "Error"]:
        for w in gw.getAllWindows():
            if w.title and keyword in w.title and w.visible:
                if "飞扬" not in (w.title or ""):
                    console.print(f"  [red]发现错误弹窗: {w.title}[/red]")
                    press_key("esc")
                    time.sleep(0.5)
                    return False
    return True


# ══════════════════════════════════════════════════════
#  退出
# ══════════════════════════════════════════════════════
def exit_bill():
    console.print("\n[bold]-- 退出单据 --[/bold]")
    press_key("esc")
    time.sleep(0.5)


# ══════════════════════════════════════════════════════
#  主流程
# ═════════════════════════════════════════════════════
def main():
    console.print(Panel(
        "[bold]飞扬动力 · 财务自动开单工具[/bold]\n"
        "严格按 PDF 步骤：启动 -> 登录 -> 开单 -> 选文件 -> 保存",
        title="自动开单 v2",
        border_style="cyan",
    ))

    missing = []
    if not HAS_PYAUTOGUI:
        missing.append("pyautogui")
    if not HAS_PYGETWINDOW:
        missing.append("pygetwindow")
    if not HAS_PYPERCLIP:
        missing.append("pyperclip")

    if missing:
        console.print(f"\n[red]缺少依赖: {', '.join(missing)}[/red]")
        console.print(f"[yellow]pip install {' '.join(missing)}[/yellow]")
        return

    if "--screenshot" in sys.argv:
        SCREENSHOT_DIR.mkdir(exist_ok=True)
        console.print("[dim]截图目录已创建: screenshots/[/dim]")
        return

    # 解析参数
    args = [a for a in sys.argv[1:] if a not in ("--dry-run", "--from-step")]
    dry_run = "--dry-run" in sys.argv
    from_step = 1

    for i, a in enumerate(sys.argv[1:]):
        if a == "--from-step" and i + 2 < len(sys.argv):
            try:
                from_step = int(sys.argv[i + 2])
            except ValueError:
                pass
            break

    folder_arg = None
    for a in args:
        if not a.startswith("--"):
            folder_arg = a
            break

    # 步骤1
    console.print("\n[bold]-- 步骤1: 选择订单文件夹 --[/bold]")
    if folder_arg:
        folder_path = folder_arg
    else:
        folder_path = Prompt.ask("文件夹路径", default=os.getcwd())

    config = load_config()
    customer_name, files, folder_name = scan_folder(folder_path, config)
    if not customer_name or not files:
        return

    # 预览
    console.print(f"\n[bold]文件预览:[/bold]")
    for i, f in enumerate(files[:8], 1):
        console.print(f"  {i}. {Path(f).name}")
    if len(files) > 8:
        console.print(f"  ... 共 {len(files)} 个")

    if folder_arg:
        confirmed = True
    else:
        confirmed = Confirm.ask("\n确认开始自动开单？")
    if not confirmed:
        console.print("[yellow]已取消[/yellow]")
        return

    if dry_run:
        console.print("\n[green][OK] dry-run 模式完成[/green]")
        return

    if from_step > 1:
        console.print(f"[yellow]从步骤 {from_step} 开始（跳过前面步骤）[/yellow]")

    try:
        if from_step <= 2:
            if not launch_feiyang():
                return
        else:
            console.print("[dim]跳过步骤2[/dim]")

        if from_step <= 3:
            do_login()
        else:
            console.print("[dim]跳过步骤3[/dim]")

        if from_step <= 4:
            new_bill()
        else:
            console.print("[dim]跳过步骤4[/dim]")

        if from_step <= 5:
            fill_customer(customer_name)
        else:
            console.print("[dim]跳过步骤5[/dim]")

        if from_step <= 6:
            select_files(files, folder_path)
        else:
            console.print("[dim]跳过步骤6[/dim]")

        if from_step <= 7:
            success = process_and_save()
        else:
            success = True

        if success:
            exit_bill()
            console.print(Panel(
                f"[bold green][OK] 开单完成[/bold green]\n"
                f"客户: {customer_name}\n文件: {len(files)} 个",
                title="成功",
                border_style="green",
            ))
        else:
            console.print(Panel(
                "[bold red] 开单未完成[/bold red]\n请手动检查并保存",
                border_style="red",
            ))

    except KeyboardInterrupt:
        console.print("\n[yellow]用户中断[/yellow]")
    except Exception as e:
        console.print(f"\n[red]出错: {e}[/red]")
        console.print(traceback.format_exc())


if __name__ == "__main__":
    main()
