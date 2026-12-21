#Requires -RunAsAdministrator
<#
Installs Task Scheduler Dashboard as a Windows startup task, so it runs in the
background from boot without anyone signed in. Start it with install-service.bat.

It runs as the Windows account you enter. Task Scheduler stores that account's
password; this script never writes it to disk. Use a dedicated, least-privilege
account where possible: the dashboard can run and create tasks as that account.
#>
param(
    [string]$User = "$env:USERDOMAIN\$env:USERNAME"
)
$ErrorActionPreference = 'Stop'
Import-Module ScheduledTasks

$TaskName = 'Task Scheduler Dashboard'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$LogFile = Join-Path $Root 'dashboard-service.log'

if (-not (Test-Path (Join-Path $Root 'app.py'))) { throw "app.py not found in $Root." }
$uv = (Get-Command uv.exe -ErrorAction SilentlyContinue).Source
if (-not $uv) { throw 'uv was not found. Install uv first (see the README), then run this again.' }

Write-Host "Installing dependencies in $Root ..."
& $uv --directory $Root sync --no-dev
if ($LASTEXITCODE) { throw 'uv sync failed.' }

$cred = Get-Credential -UserName $User -Message 'Windows account that runs the dashboard. Task Scheduler stores its password.'
if (-not $cred) { throw 'Cancelled.' }

# cmd.exe only to append the dashboard's output to a log file; nobody sees a startup task's console.
$command = "`"$uv`" --directory `"$Root`" run --no-dev python app.py >> `"$LogFile`" 2>&1"
$action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\cmd.exe" -Argument "/d /c `"$command`"" -WorkingDirectory $Root
$trigger = New-ScheduledTaskTrigger -AtStartup
# Zero time limit: Task Scheduler would otherwise stop the dashboard after 72 hours.
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -StartWhenAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName $TaskName -Description 'Runs Task Scheduler Dashboard on http://127.0.0.1:8765' `
    -Action $action -Trigger $trigger -Settings $settings -RunLevel Limited `
    -User $cred.UserName -Password $cred.GetNetworkCredential().Password -Force | Out-Null
Start-ScheduledTask -TaskName $TaskName

Write-Host 'Starting the dashboard ...'
$ready = $false
foreach ($i in 1..20) {
    Start-Sleep -Seconds 2
    try { Invoke-RestMethod -Uri 'http://127.0.0.1:8765/api/setup' -TimeoutSec 3 | Out-Null; $ready = $true; break } catch { }
}
if ($ready) {
    Write-Host "Installed. The dashboard starts with Windows as $($cred.UserName)."
    Write-Host 'Open http://127.0.0.1:8765 (the first visit asks you to create the password).'
} else {
    Write-Warning "The task is installed but the dashboard did not answer yet. Check $LogFile and the task '$TaskName' in Task Scheduler."
}
Write-Host 'To remove it, run uninstall-service.bat as administrator.'
