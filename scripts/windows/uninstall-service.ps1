#Requires -RunAsAdministrator
# Stops and removes the Task Scheduler Dashboard startup task. config.json, auth.json and audit.sqlite3 are kept.
$ErrorActionPreference = 'Stop'
Import-Module ScheduledTasks
$TaskName = 'Task Scheduler Dashboard'

$task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if (-not $task) { Write-Host 'Not installed.'; exit 0 }
Stop-ScheduledTask -InputObject $task
Unregister-ScheduledTask -InputObject $task -Confirm:$false

# Stopping the task ends cmd.exe; the Python process under it can outlive it and keep the port.
$listeners = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue
foreach ($procId in @($listeners.OwningProcess | Select-Object -Unique)) {
    $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
    if ($proc -and $proc.ProcessName -match '^python') { Stop-Process -Id $procId -Force }
}
Write-Host 'Removed. config.json, auth.json and audit.sqlite3 are kept.'
