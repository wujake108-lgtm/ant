@echo off
chcp 65001 >nul
echo 正在创建批量开单桌面快捷方式...

set PYTHON=python
set SCRIPT=%~dp0batch_bill.py
set DESKTOP=%USERPROFILE%\Desktop

if exist "%PYTHON%" goto create
where python >nul 2>nul && goto create
echo 未找到 Python，请手动创建快捷方式
pause
exit /b

:create
echo [InternetShortcut] > "%DESKTOP%\飞扬动力-批量开单.url"
echo URL="%PYTHON%" "%SCRIPT%" >> "%DESKTOP%\飞扬动力-批量开单.url"
echo IconFile=%SystemRoot%\System32\shell32.dll >> "%DESKTOP%\飞扬动力-批量开单.url"
echo IconIndex=4 >> "%DESKTOP%\飞扬动力-批量开单.url"

echo 完成！桌面已创建快捷方式: 飞扬动力-批量开单.url
echo.
echo 用法: 双击运行 -> 输入父目录路径 -> 自动遍历所有子文件夹逐个开单
echo.
echo 也可命令行直接运行: python batch_bill.py "F:\2026年5月"
pause
