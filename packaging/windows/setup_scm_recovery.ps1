# setup_scm_recovery.ps1 - Configure Windows Service Control Manager (SCM) Recovery Actions
# Sets automatic restart on unexpected service termination (crash, kill, SIGKILL)

Param(
    [string]$ServiceName = "AuraResilienceService"
)

Write-Host "======================================================================" -ForegroundColor Cyan
Write-Host " Configuring SCM Recovery Actions for Service: $ServiceName" -ForegroundColor Cyan
Write-Host "======================================================================" -ForegroundColor Cyan

# Check for Administrator elevation
$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) {
    Write-Error "This script requires Administrator privileges. Please re-run from an elevated PowerShell window."
    exit 1
}

# Configure service failure recovery using sc.exe
# reset= 0 (never reset failure count)
# actions= restart/1000/restart/1000/restart/1000 (restart after 1000ms delay)
$cmd = "sc.exe failure $ServiceName reset= 0 actions= restart/1000/restart/1000/restart/1000"
Write-Host "[*] Executing: $cmd" -ForegroundColor Yellow
Invoke-Expression $cmd

# Verify configuration
Write-Host "[*] Querying configured failure actions:" -ForegroundColor Yellow
sc.exe qfailure $ServiceName

Write-Host "`n[SUCCESS] SCM recovery configuration complete." -ForegroundColor Green
Write-Host "Even if the process is forcibly killed by taskkill /F, the OS will resurrect it." -ForegroundColor Green
