@echo off
chcp 65001 >/dev/null
echo 正在创建桌面快捷方式...

set PYTHON=python
set SCRIPT=%~dp0quick_open_bill.py
set DESKTOP=%USERPROFILE%\Desktop

if exist "%PYTHON%" goto create
where python >/dev/null 2>/dev/null && goto create
echo 未找到 Python，请手动创建快捷方式
pause
exit /b

:create
echo [InternetShortcut] > "%DESKTOP%\飞扬动力-加工制作单.url"
echo URL="%PYTHON%" "%SCRIPT%" >> "%DESKTOP%\飞扬动力-加工制作单.url"
echo IconFile=%SystemRoot%\System32\shell32.dll >> "%DESKTOP%\飞扬动力-加工制作单.url"
echo IconIndex=13 >> "%DESKTOP%\飞扬动力-加工制作单.url"

echo 完成！桌面已创建快捷方式
echo.
echo 右键点击快捷方式 -> 属性 -> 可以设置快捷键（如 Ctrl+Alt+K）
pause
