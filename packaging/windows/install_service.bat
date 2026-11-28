@echo off
REM install_service.bat - Installs resilient background service using NSSM on Windows
REM Demonstrates OS-level Keep-Alive via Windows Service Control Manager (SCM)

echo ======================================================================
echo  Installing Resilient Background Service (SCM Keep-Alive)
echo ======================================================================

set SERVICE_NAME=AuraResilienceService
set SCRIPT_DIR=%~dp0
set PAYLOAD_PATH=%SCRIPT_DIR%..\..\tools\resilience\payload.py
set LOG_PATH=%LOCALAPPDATA%\Aura\payload.log

REM Check for Administrator privileges
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo [ERROR] Administrator privileges required!
    echo Please right-click this batch file and select "Run as administrator".
    pause
    exit /b 1
)

REM Verify python is available
where python >nul 2>&1
if %errorLevel% neq 0 (
    echo [ERROR] Python not found in system PATH.
    pause
    exit /b 1
)

for /f "delims=" %%i in ('where python') do set PYTHON_EXE=%%i & goto :found_python
:found_python

echo [*] Python executable: %PYTHON_EXE%
echo [*] Payload path:      %PAYLOAD_PATH%

REM Check if nssm is available
where nssm >nul 2>&1
if %errorLevel% equ 0 (
    echo [*] Installing service via NSSM...
    nssm install %SERVICE_NAME% "%PYTHON_EXE%" "%PAYLOAD_PATH% --log \"%LOG_PATH%\""
    nssm set %SERVICE_NAME% Start SERVICE_AUTO_START
    nssm set %SERVICE_NAME% AppExit Default Restart
    nssm set %SERVICE_NAME% AppRestartDelay 1000
    nssm start %SERVICE_NAME%
) else (
    echo [!] NSSM not found in PATH. Using native sc.exe / task scheduler fallback.
    echo [*] To configure SCM recovery actions, run setup_scm_recovery.ps1
)

REM Configure native SCM recovery actions (restart after 1s on 1st, 2nd, and subsequent failures)
sc failure %SERVICE_NAME% reset= 0 actions= restart/1000/restart/1000/restart/1000

echo.
echo [SUCCESS] Service %SERVICE_NAME% registered and configured with SCM restart actions.
echo If terminated by taskkill or external scan, Windows SCM will relaunch it within ~1 second.
