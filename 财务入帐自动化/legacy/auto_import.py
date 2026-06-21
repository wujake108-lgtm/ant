#!/usr/bin/env python3
"""
飞扬动力财务自动入帐工具
从文件夹和文件名中提取订单信息，自动导入飞扬动力财务软件。
"""

import os
import re
import json
import time
import sys
import traceback
from pathlib import Path
from dataclasses import dataclass, field

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.prompt import Prompt, Confirm
    from rich import box
except ImportError:
    print("需要安装 rich 库，请运行: pip install rich")
    sys.exit(1)

try:
    import pyautogui
    pyautogui.FAILSAFE = True  # 鼠标移到左上角可中断
    HAS_PYAUTOGUI = True
except ImportError:
    HAS_PYAUTOGUI = False

console = Console()

# ── 配置 ──────────────────────────────────────────────
CONFIG_PATH = Path(__file__).parent / "config.json"


def load_config():
    if CONFIG_PATH.exists():
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    return {}


# ── 文件名解析 ─────────────────────────────────────────
VALID_EXTENSIONS = {".jpg", ".jpeg", ".png", ".pdf", ".cdr"}
INVALID_PATTERNS = [
    r"点货预览图",
    r"工艺预览图",
    r"预览图",
    r"新建\s*文本文档",
    r"切割文件",
    r"工艺",
    r"预览",
    r"说明",
    r"地址",
]


def is_valid_order_file(filename: str) -> bool:
    """判断是否是有效的订单文件"""
    ext = Path(filename).suffix.lower()
    if ext not in VALID_EXTENSIONS:
        return False
    name = Path(filename).stem
    for pattern in INVALID_PATTERNS:
        if re.search(pattern, name):
            return False
    return True


@dataclass
class OrderItem:
    customer: str        # 客户名称
    project: str         # 项目名称
    material: str        # 材质工艺
    width: str           # 宽度
    height: str          # 高度
    quantity: int        # 数量
    unit: str            # 单位
    filename: str        # 原始文件名
    folder: str          # 来源文件夹
    filepath: str        # 完整路径
    notes: str = ""      # 备注


def parse_filename(filename: str, customer: str, folder: str) -> OrderItem | None:
    """解析文件名，提取项目、材质、尺寸、数量"""
    name = Path(filename).stem

    # 去掉 ◆ 前缀
    name = re.sub(r"^◆\s*", "", name)

    # 提取尺寸 - 支持多种格式
    # 【宽40.01cm×高48.64cm】 / 【110cm×51cm】 / 21×77CM
    size_match = re.search(
        r"【?\s*(?:宽)?\s*([\d.]+)\s*(?:cm|CM|厘米)?\s*[×xX*]\s*(?:高)?\s*([\d.]+)\s*(?:cm|CM|厘米)?\s*】?",
        name
    )

    width = ""
    height = ""
    if size_match:
        width = size_match.group(1)
        height = size_match.group(2)
        name = name[:size_match.start()] + name[size_match.end():]

    # 提取数量 - 支持多种格式
    # 10个 / 2张 / 3张【...】
    qty_match = re.search(r"(\d+)\s*([个张块套件幅面])", name)
    quantity = 0
    unit = ""
    if qty_match:
        quantity = int(qty_match.group(1))
        unit = qty_match.group(2)
        name = name[:qty_match.start()] + name[qty_match.end():]

    # 清理后剩下的就是项目和材质
    # 通常格式: 项目名称  材质描述 (多空格分隔)
    parts = re.split(r"\s{2,}", name.strip())

    project = ""
    material = ""
    if len(parts) >= 2:
        project = parts[0].strip()
        material = " ".join(p.strip() for p in parts[1:])
    elif len(parts) == 1:
        # 无法区分项目和材质，全部作为项目
        project = parts[0].strip()
        material = ""

    if not project:
        return None

    return OrderItem(
        customer=customer,
        project=project,
        material=material,
        width=width,
        height=height,
        quantity=quantity,
        unit=unit,
        filename=filename,
        folder=folder,
        filepath="",
    )


# ── 文件夹扫描 ─────────────────────────────────────────
def _process_folder(folder_path: Path, folder_name: str, config: dict) -> tuple[list[OrderItem], list[str]]:
    """处理单个文件夹，返回 (items, skipped)"""
    mapping = config.get("customer_mapping", {})
    items = []
    skipped = []

    # 匹配客户名称
    customer = ""
    for key, value in mapping.items():
        if key in folder_name:
            customer = value
            break
    if not customer:
        customer = folder_name

    console.print(f"\n[bold cyan]📁 {folder_name}[/bold cyan] → 客户: {customer}")

    for file_path in sorted(folder_path.iterdir()):
        if not file_path.is_file():
            continue

        filename = file_path.name
        if not is_valid_order_file(filename):
            skipped.append(f"{folder_name}/{filename}")
            continue

        item = parse_filename(filename, customer, folder_name)
        if item:
            item.filepath = str(file_path)
            items.append(item)
            console.print(f"  ✓ {filename}")
        else:
            skipped.append(f"{folder_name}/{filename}")
            console.print(f"  ✗ 解析失败: {filename}")

    return items, skipped


def scan_directory(target_dir: str, config: dict) -> list[OrderItem]:
    """扫描目标目录，解析所有订单文件
    支持两种模式：
      1. 目标目录本身就是订单文件夹（直接包含文件）
      2. 目标目录包含多个子文件夹（每个子文件夹是一个订单）
    """
    all_items = []
    all_skipped = []
    target = Path(target_dir)

    if not target.is_dir():
        console.print(f"[red]目录不存在: {target_dir}[/red]")
        return all_items

    files = [f for f in target.iterdir() if f.is_file()]
    subdirs = [d for d in target.iterdir() if d.is_dir()]

    if files:
        # 模式1: 当前文件夹直接包含文件
        folder_items, folder_skipped = _process_folder(target, target.name, config)
        all_items.extend(folder_items)
        all_skipped.extend(folder_skipped)

    if subdirs:
        # 模式2: 包含子文件夹
        for subdir in sorted(subdirs):
            folder_items, folder_skipped = _process_folder(subdir, subdir.name, config)
            all_items.extend(folder_items)
            all_skipped.extend(folder_skipped)

    if all_skipped:
        console.print(f"\n[yellow]跳过 {len(all_skipped)} 个文件:[/yellow]")
        for s in all_skipped:
            console.print(f"  · {s}")

    return all_items


# ── 预览表格 ────────────────────────────────────────────
def show_preview(items: list[OrderItem]):
    """在终端显示解析结果预览"""
    table = Table(
        title="订单解析预览",
        box=box.ROUNDED,
        show_header=True,
        header_style="bold magenta",
    )
    table.add_column("#", style="dim", width=4)
    table.add_column("客户", width=12)
    table.add_column("项目", width=15)
    table.add_column("材质", width=25)
    table.add_column("尺寸(cm)", width=15)
    table.add_column("数量", width=8)
    table.add_column("文件", width=35)

    for i, item in enumerate(items, 1):
        size = f"{item.width}×{item.height}" if item.width else "?"
        qty = f"{item.quantity}{item.unit}" if item.quantity else "?"
        table.add_row(
            str(i),
            item.customer,
            item.project,
            item.material,
            size,
            qty,
            item.filename[:30],
        )

    console.print(table)
    console.print(f"\n[green]共解析 {len(items)} 条订单[/green]")


# ── 飞扬动力 UI 自动化 ─────────────────────────────────

def paste_chinese_text(text: str):
    """通过剪贴板粘贴中文文本（pyautogui.write 不支持中文）"""
    if not text:
        return
    import pyperclip
    old_clipboard = pyperclip.paste()
    pyperclip.copy(text)
    time.sleep(0.2)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.2)
    pyperclip.copy(old_clipboard)  # 恢复剪贴板


def activate_feiyang_window(window_title: str = "飞扬动力") -> bool:
    """激活飞扬动力窗口"""
    if not HAS_PYAUTOGUI:
        console.print("[red]未安装 pyautogui，无法自动导入[/red]")
        console.print("请运行: pip install pyautogui")
        return False

    try:
        import pygetwindow as gw
        windows = gw.getWindowsWithTitle(window_title)
        if windows:
            windows[0].activate()
            time.sleep(0.5)
            return True
        console.print(f"[red]未找到窗口: {window_title}[/red]")
        return False
    except Exception as e:
        console.print(f"[red]激活窗口失败: {e}[/red]")
        return False


def import_one_item(item: OrderItem, config: dict, delay: float = 0.5):
    """模拟操作飞扬动力，录入一条订单"""
    hotkeys = config.get("feiyang_dongli", {}).get("hotkeys", {})

    # 1. 新建订单
    pyautogui.hotkey("ctrl", "n")
    time.sleep(delay)

    # 2. 输入客户名称（中文用剪贴板）
    paste_chinese_text(item.customer)
    time.sleep(delay)
    pyautogui.press("tab")
    time.sleep(delay)

    # 3. 输入项目名称
    paste_chinese_text(item.project)
    time.sleep(delay)
    pyautogui.press("tab")
    time.sleep(delay)

    # 4. 输入材质
    if item.material:
        paste_chinese_text(item.material)
    time.sleep(delay)
    pyautogui.press("tab")
    time.sleep(delay)

    # 5. 输入尺寸
    if item.width and item.height:
        pyautogui.write(f"{item.width}*{item.height}", interval=0.05)
    time.sleep(delay)
    pyautogui.press("tab")
    time.sleep(delay)

    # 6. 输入数量
    if item.quantity:
        pyautogui.write(str(item.quantity), interval=0.05)
    time.sleep(delay)

    # 7. 保存
    pyautogui.hotkey("ctrl", "s")
    time.sleep(delay)


def auto_import(items: list[OrderItem], config: dict):
    """批量导入所有订单到飞扬动力"""
    if not HAS_PYAUTOGUI:
        console.print("[red]pyautogui 未安装，无法执行自动导入[/red]")
        return

    window_title = config.get("feiyang_dongli", {}).get("window_title", "飞扬动力")
    delay = config.get("feiyang_dongli", {}).get("delay", 0.5)

    console.print(Panel(
        f"[yellow]⚠️ 自动导入即将开始[/yellow]\n"
        f"窗口: {window_title}\n"
        f"订单数: {len(items)}\n"
        f"[bold red]将鼠标移到屏幕左上角可紧急停止![/bold red]",
        title="确认导入",
    ))

    if not Confirm.ask("确认开始自动导入？"):
        console.print("[yellow]已取消导入[/yellow]")
        return

    if not activate_feiyang_window(window_title):
        return

    console.print(f"\n[bold green]开始导入 {len(items)} 条订单...[/bold green]\n")

    for i, item in enumerate(items, 1):
        console.print(f"[{i}/{len(items)}] 正在导入: {item.filename}")
        try:
            import_one_item(item, config, delay)
            console.print(f"  ✓ 成功")
        except Exception as e:
            console.print(f"  ✗ 失败: {e}")

    console.print(f"\n[bold green]导入完成! 共 {len(items)} 条[/bold green]")


# ── 主流程 ─────────────────────────────────────────────
def main():
    console.print(Panel(
        "[bold]飞扬动力 · 财务自动入帐工具[/bold]\n"
        "自动解析文件名 → 生成订单 → 导入财务软件",
        title="广告物料生产 财务入帐自动化",
    ))

    config = load_config()
    if not config:
        console.print("[yellow]未找到 config.json，使用默认配置[/yellow]")

    # 选择目标目录
    target_dir = Prompt.ask(
        "\n请输入订单文件夹路径",
        default=os.getcwd(),
    )

    console.print(f"\n[bold]扫描目录: {target_dir}[/bold]")
    items = scan_directory(target_dir, config)

    if not items:
        console.print("[red]未解析到任何订单，请检查文件名格式和配置文件[/red]")
        return

    # 预览
    show_preview(items)

    # 确认
    if Confirm.ask("\n确认以上解析结果并开始导入飞扬动力？"):
        auto_import(items, config)
    else:
        console.print("[yellow]已取消操作[/yellow]")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        console.print("\n[yellow]用户手动中断[/yellow]")
    except Exception as e:
        console.print(f"\n[red]程序出错: {e}[/red]")
        console.print(traceback.format_exc())
    finally:
        input("\n按回车键退出...")
