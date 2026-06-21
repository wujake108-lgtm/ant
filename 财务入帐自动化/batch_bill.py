#!/usr/bin/env python3
"""
飞扬动力 - 批量自动开单工具
遍历指定父目录下的所有子文件夹，逐个开单

已处理（名称以 + 结尾）的文件夹自动跳过。
每跑完一个单，文件夹重命名加 + 号，避免重复处理。
"""

import os
import sys
import time
import json
from pathlib import Path
from datetime import datetime

# 复用 quick_open_bill.py 的开单逻辑
# 这里直接 import 它的 auto_bill 函数，避免重复代码
SCRIPT_DIR = Path(__file__).parent
sys.path.insert(0, str(SCRIPT_DIR))

from quick_open_bill import (
    auto_bill,
    load_customer_mapping,
    LOGS_DIR,
)

try:
    from rich.console import Console
    from rich.panel import Panel
    from rich.table import Table
    from rich.prompt import Prompt, Confirm
except ImportError:
    Console = None


console = Console() if Console else None


def rich_print(msg: str):
    if console:
        console.print(msg)
    else:
        # 去掉 rich 标签的纯文本回退
        import re
        clean = re.sub(r"\[/?[^\]]*\]", "", msg)
        print(clean)


def scan_subfolders(parent_dir: str) -> list:
    """扫描父目录，返回 (待处理列表, 已处理列表)"""
    parent = Path(parent_dir)
    if not parent.is_dir():
        rich_print(f"[red]目录不存在: {parent_dir}[/red]")
        return [], []

    pending = []
    done = []

    for item in sorted(parent.iterdir()):
        if not item.is_dir():
            continue
        if item.name.endswith("+"):
            done.append(item)
        else:
            pending.append(item)

    return pending, done


def run_batch(parent_dir: str, dry_run: bool = False):
    """批量开单：遍历子文件夹，逐个处理"""

    # ── 标题 ──
    if console:
        console.print(Panel(
            "[bold]飞扬动力 · 批量自动开单[/bold]\n"
            "扫描子文件夹 → 逐个开单 → 标记已完成 → 汇总报告",
            title="批量开单",
            border_style="cyan",
        ))
    else:
        print("=" * 50)
        print("  飞扬动力 · 批量自动开单")
        print("=" * 50)

    # ── 扫描 ──
    pending, done = scan_subfolders(parent_dir)

    rich_print(f"\n[bold]目录:[/bold] {parent_dir}")
    rich_print(f"  待处理: [yellow]{len(pending)}[/yellow] 个")
    rich_print(f"  已完成: [green]{len(done)}[/green] 个")

    if done:
        rich_print("\n[dim]已完成文件夹:[/dim]")
        for d in done:
            rich_print(f"  [green]✓[/green] {d.name}")

    if not pending:
        rich_print("\n[yellow]没有待处理的文件夹，退出[/yellow]")
        return

    # ── 列出待处理 ──
    rich_print("\n[bold]待处理文件夹:[/bold]")
    for i, p in enumerate(pending, 1):
        rich_print(f"  {i}. {p.name}")

    # ── 确认 ──
    if dry_run:
        rich_print("\n[green][OK] dry-run 模式，不执行实际操作[/green]")
        return

    if console:
        ok = Confirm.ask("\n确认开始批量开单？")
    else:
        ok = input("\n确认开始批量开单？(y/n): ").strip().lower() in ("y", "yes")
    if not ok:
        rich_print("[yellow]已取消[/yellow]")
        return

    # ── 逐单处理 ──
    results = []  # (folder_name, status, elapsed)
    total_started = time.time()

    for i, folder in enumerate(pending, 1):
        folder_path = str(folder)
        folder_name = folder.name

        rich_print(f"\n{'='*60}")
        rich_print(f"[bold cyan]>>> [{i}/{len(pending)}] {folder_name}[/bold cyan]")
        rich_print(f"{'='*60}")

        started = time.time()
        try:
            # 调用开单函数（auto_bill 内部会处理客户映射、开单、保存、标记）
            auto_bill(folder_path=folder_path)
            elapsed = int(time.time() - started)
            results.append((folder_name, "成功", elapsed))
            rich_print(f"\n[green][OK] {folder_name} 开单成功 ({elapsed}s)[/green]")
        except KeyboardInterrupt:
            rich_print(f"\n[yellow]用户中断，剩余 {len(pending)-i} 个未处理[/yellow]")
            results.append((folder_name, "中断", int(time.time() - started)))
            break
        except Exception as e:
            elapsed = int(time.time() - started)
            results.append((folder_name, f"失败: {e}", elapsed))
            rich_print(f"\n[red][ERR] {folder_name} 开单失败: {e}[/red]")

        # 单与单之间短暂休息，给系统缓冲
        if i < len(pending):
            rich_print("\n[dim]等待 2 秒后处理下一个...[/dim]")
            time.sleep(2)

    # ── 汇总报告 ──
    total_elapsed = int(time.time() - total_started)
    success_count = sum(1 for _, s, _ in results if s == "成功")
    fail_count = len(results) - success_count

    rich_print(f"\n{'='*60}")
    if console:
        table = Table(title=f"批量开单汇总 — 共 {len(results)} 单，耗时 {total_elapsed}s")
        table.add_column("#", justify="right", style="dim")
        table.add_column("文件夹")
        table.add_column("结果", justify="center")
        table.add_column("耗时", justify="right")

        for i, (name, status, elapsed) in enumerate(results, 1):
            if status == "成功":
                style = "green"
                icon = "✓"
            elif status == "中断":
                style = "yellow"
                icon = "⏸"
            else:
                style = "red"
                icon = "✗"
            table.add_row(str(i), name, f"[{style}]{icon} {status}[/{style}]", f"{elapsed}s")

        console.print(table)
    else:
        print(f"\n批量开单汇总 — 共 {len(results)} 单，耗时 {total_elapsed}s")
        print(f"-" * 50)
        for i, (name, status, elapsed) in enumerate(results, 1):
            icon = "✓" if status == "成功" else ("⏸" if status == "中断" else "✗")
            print(f"  {i}. {icon} {name} — {status} ({elapsed}s)")

    rich_print(f"\n[bold]成功: [green]{success_count}[/green] | "
               f"失败: [red]{fail_count}[/red] | "
               f"总耗时: {total_elapsed}s[/bold]")
    rich_print(f"[dim]日志目录: {LOGS_DIR}[/dim]")


def main():
    folder_arg = None
    dry_run = "--dry-run" in sys.argv

    for arg in sys.argv[1:]:
        if not arg.startswith("--"):
            folder_arg = arg
            break

    if not folder_arg:
        if console:
            folder_arg = Prompt.ask("请输入订单父目录路径（包含多个子文件夹）", default=os.getcwd())
        else:
            folder_arg = input("请输入订单父目录路径: ").strip()
            if not folder_arg:
                folder_arg = os.getcwd()

    try:
        run_batch(folder_arg, dry_run=dry_run)
    except KeyboardInterrupt:
        rich_print("\n[yellow]已取消[/yellow]")
    except Exception as e:
        rich_print(f"\n[red]出错: {e}[/red]")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
