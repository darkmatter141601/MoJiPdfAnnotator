@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo 正在检查依赖...
python -c "import fitz, PyQt6" >nul 2>&1
if errorlevel 1 (
    echo 首次运行，安装依赖中，请稍候...
    python -m pip install -r requirements.txt
)

echo 启动墨迹PDF批注...
start "" pythonw main.py %*
