@echo off
chcp 65001 >nul
setlocal

echo [1/3] Checking Python & installing dependencies...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies.
    pause
    exit /b 1
)

echo [2/3] Cleaning previous build artifacts...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist SoulDungeon.spec del /q SoulDungeon.spec

echo [3/3] Building SoulDungeon.exe (single file, no console)...
python -m PyInstaller --noconfirm --clean --onefile --windowed --name SoulDungeon main.py
if errorlevel 1 (
    echo [ERROR] PyInstaller build failed.
    pause
    exit /b 1
)

echo.
echo [DONE] Output: dist\SoulDungeon.exe
echo Place it outside Program Files if you want save.json stored beside the exe.
pause
