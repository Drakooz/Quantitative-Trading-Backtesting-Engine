@echo off
REM Launcher for QuantBacktestEngine.exe
REM Runs the GUI application

cd /d "%~dp0"

echo.
echo ============================================
echo   Quantitative Trading Backtesting Engine
echo ============================================
echo.

if exist "dist\QuantBacktestEngine\QuantBacktestEngine.exe" (
    echo Launching GUI...
    start "" "dist\QuantBacktestEngine\QuantBacktestEngine.exe"
) else (
    echo ERROR: Executable not found!
    echo Please run build_exe.py first to create the executable.
    pause
)