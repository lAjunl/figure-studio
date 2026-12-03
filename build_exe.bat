@echo off
cd /d "%~dp0"
python -m PyInstaller --noconfirm --clean FigureStudio.spec
echo.
echo Build finished. See dist\FigureStudio.exe
pause
