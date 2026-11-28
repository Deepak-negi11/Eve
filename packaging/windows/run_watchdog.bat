@echo off
REM run_watchdog.bat - Simple process supervisor loop for resilience testing
REM Restarts the target application if terminated by an external scanner or user-mode kill.

set TARGET_APP=%~1
if "%TARGET_APP%"=="" (
    set TARGET_APP=%~dp0..\..\dist\AuraGhost.exe
)

echo ======================================================================
echo  Starting Process Watchdog Loop
echo  Target: %TARGET_APP%
echo ======================================================================

:loop
echo [%time%] Starting target process: %TARGET_APP%
start /b /wait "" "%TARGET_APP%"
echo [%time%] Target process exited or was terminated! Restarting in 2 seconds...
timeout /t 2 /nobreak >nul
goto loop
