; ══════════════════════════════════════════════════════
;  飞扬动力 - 加工制作单快速启动
;  保存为 .ahk 文件，双击运行（需安装 AutoHotkey）
; ══════════════════════════════════════════════════════

; ── 配置 ──
fyWindowTitle := "飞扬动力"        ; 窗口标题关键字
fyExePath := "D:\飞扬动力软件\Client\pxClient.exe"
targetHotkey := "#1"               ; Win+1 = 打开加工制作单（可自定义）

; ── 快捷键 ──
Hotkey %targetHotkey%, OpenBill
return

; ── 打开加工制作单 ──
OpenBill:
    ; 1. 查找飞扬动力窗口
    WinGet, hwnd, ID, %fyWindowTitle%

    if (hwnd = "") {
        ; 软件未运行，启动它
        Run, "%fyExePath%"
        WinWait, %fyWindowTitle%, , 30
        if (ErrorLevel) {
            MsgBox, 48, 错误, 飞扬动力启动超时，请手动启动
            return
        }
        hwnd := WinExist()
    }

    ; 2. 激活窗口到前台
    WinActivate, ahk_id %hwnd%
    WinWaitActive, ahk_id %hwnd%, , 5
    Sleep, 500

    ; 3. 导航：Alt+T 打开业务处理（第3个标签页）
    ;    根据截图，顶部菜单顺序：个人中心(1) 基础档案(2) 业务处理(3)
    Send, !3
    Sleep, 300

    ; 4. 按 G 或方向键选择加工制作单
    ;    业务处理页面打开后，"加工制作单"是第一个选项
    Send, {Enter}
    Sleep, 500

    ; 5. Ctrl+N 新建
    Send, ^n
    Sleep, 1000

    return

; ── 可选：更多快捷键 ──
; #2::  ; Win+2 = 打开外协加工单
;     ; 类似上面的逻辑
; return

; #s::  ; Win+S = 保存当前单据
;     Send, ^s
; return

; #w::  ; Win+W = 退出当前单据
;     Send, {Esc}
; return
