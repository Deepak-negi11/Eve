@echo off
REM uninstall_service.bat - Removes the resilience demonstration service

set SERVICE_NAME=AuraResilienceService

net session >nul 2>&1
if %errorLevel% neq 0 (
    echo [ERROR] Administrator privileges required. Run as administrator.
    pause
    exit /b 1
)

echo [*] Stopping and removing service %SERVICE_NAME%...
where nssm >nul 2>&1
if %errorLevel% equ 0 (
    nssm stop %SERVICE_NAME%
    nssm remove %SERVICE_NAME% confirm
) else (
    sc stop %SERVICE_NAME%
    sc delete %SERVICE_NAME%
)

echo [SUCCESS] Service %SERVICE_NAME% removed.
