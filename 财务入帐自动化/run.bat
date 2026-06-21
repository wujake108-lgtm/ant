@echo off
chcp 65001 >/dev/null
echo ============================================
echo 飞扬动力 - 财务自动开单工具
echo ============================================
echo.

echo 请输入订单文件夹路径，或直接回车使用默认路径:
set /p FOLDER_PATH=
if "%FOLDER_PATH%"=="" set FOLDER_PATH=F:\2026年5月\2026-05-16\海欣三角立牌

echo.
echo 开始执行...
echo.

python quick_open_bill.py "%FOLDER_PATH%"

echo.
pause
