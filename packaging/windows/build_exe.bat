@echo off
REM build_exe.bat - Compiles the standalone Ghost Window / Resilience app on Windows
REM Uses PyInstaller to generate a single-file executable with no console window.

echo ======================================================================
echo  Building Standalone Windows Executable (PyInstaller)
echo ======================================================================

set ROOT_DIR=%~dp0..\..
cd "%ROOT_DIR%"

where pyinstaller >nul 2>&1
if %errorLevel% neq 0 (
    echo [*] Installing PyInstaller...
    pip install pyinstaller
)

echo [*] Building Ghost Window executable...
pyinstaller --noconfirm --clean --onefile --noconsole ^
    --name "AuraGhost" ^
    --distpath "%ROOT_DIR%\dist" ^
    --workpath "%ROOT_DIR%\build\pyinstaller_win" ^
    tools\ghost_window.py

if exist "%ROOT_DIR%\dist\AuraGhost.exe" (
    echo.
    echo [SUCCESS] Built %ROOT_DIR%\dist\AuraGhost.exe
    echo You can test running it directly or under the watchdog supervisor.
) else (
    echo.
    echo [ERROR] Build failed. Check compiler output above.
)
