$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Import-Module ScheduledTasks -ErrorAction Stop
function Find-ExactTask($item) {
    $matches = @(Get-ScheduledTask -TaskName $item.name -TaskPath $item.path -ErrorAction SilentlyContinue | Where-Object { $_.TaskName -ieq $item.name -and $_.TaskPath -ieq $item.path })
    if ($matches.Count -ne 1) { throw 'Configured task not found or access denied.' }
    return $matches[0]
}
function Format-Date($value) {
    if ($null -eq $value -or $value.Year -lt 2000) { return $null }
    return $value.ToString('yyyy-MM-dd HH:mm:ss')
}
$request = $env:TASK_DASHBOARD_REQUEST | ConvertFrom-Json
if ($request.operation -eq 'list') {
    $rows = @()
    foreach ($item in $request.tasks) {
        try {
            $task = Find-ExactTask $item
            $info = Get-ScheduledTaskInfo -InputObject $task
            $rows += [pscustomobject]@{id=$item.id; state=[string]$task.State; last_run=(Format-Date $info.LastRunTime); next_run=(Format-Date $info.NextRunTime); last_result=[long]$info.LastTaskResult; missed_runs=$info.NumberOfMissedRuns; enabled=[bool]$task.Settings.Enabled; multiple_instances=[string]$task.Settings.MultipleInstances}
        } catch {
            $rows += [pscustomobject]@{id=$item.id; state='Unavailable'; error='Task not found, inaccessible, or status query failed.'}
        }
    }
    ConvertTo-Json -InputObject $rows -Depth 5 -Compress
} elseif ($request.operation -eq 'discover') {
    # Read-only listing for the task picker; tasks this identity cannot read are skipped.
    $rows = @(Get-ScheduledTask -ErrorAction SilentlyContinue | Select-Object -First 5000 | ForEach-Object { [pscustomobject]@{path=$_.TaskPath; name=$_.TaskName; state=[string]$_.State} })
    ConvertTo-Json -InputObject @($rows) -Depth 3 -Compress
} else {
    $task = Find-ExactTask $request.task
    switch ($request.operation) {
        'run' {
            if ([string]$task.State -ne 'Ready' -or -not $task.Settings.Enabled) { throw 'Task is not ready or is already running.' }
            if ([string]$task.Settings.MultipleInstances -ne 'IgnoreNew') { throw 'Manual run requires existing IgnoreNew multiple-instance policy for duplicate protection.' }
            Start-ScheduledTask -InputObject $task
        }
        'stop' { if ([string]$task.State -ne 'Running') { throw 'Task is not running.' }; Stop-ScheduledTask -InputObject $task }
        'enable' { Enable-ScheduledTask -InputObject $task | Out-Null }
        'disable' { if ([string]$task.State -eq 'Running') { throw 'Stop running task before disabling.' }; Disable-ScheduledTask -InputObject $task | Out-Null }
        default { throw 'Unsupported operation.' }
    }
    ConvertTo-Json -InputObject @{accepted=$true} -Compress
}
