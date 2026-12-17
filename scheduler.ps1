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
} elseif ($request.operation -eq 'create') {
    # Values arrive as data from JSON and are passed as parameters, never evaluated as script.
    $item = $request.task; $spec = $request.spec
    $existing = @(Get-ScheduledTask -TaskName $item.name -TaskPath $item.path -ErrorAction SilentlyContinue | Where-Object { $_.TaskName -ieq $item.name -and $_.TaskPath -ieq $item.path })
    if ($existing.Count -gt 0) { throw 'A task with this name already exists in Windows Task Scheduler.' }
    $actionArgs = @{ Execute = $spec.program }
    if ($spec.arguments) { $actionArgs.Argument = $spec.arguments }
    if ($spec.working_dir) { $actionArgs.WorkingDirectory = $spec.working_dir }
    $action = New-ScheduledTaskAction @actionArgs
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    if ($spec.start) { $at = [datetime]::ParseExact($spec.start, 'yyyy-MM-ddTHH:mm', [Globalization.CultureInfo]::InvariantCulture) }
    switch ($spec.trigger) {
        'once' { $trigger = New-ScheduledTaskTrigger -Once -At $at }
        'daily' { $trigger = New-ScheduledTaskTrigger -Daily -At $at }
        'weekly' { $trigger = New-ScheduledTaskTrigger -Weekly -At $at -DaysOfWeek ([string[]]$spec.days) }
        'logon' { $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user }
        'startup' { $trigger = New-ScheduledTaskTrigger -AtStartup }
        default { throw 'Unsupported operation.' }
    }
    if ($spec.repeat_minutes) {
        $interval = New-TimeSpan -Minutes ([int]$spec.repeat_minutes)
        # Once repeats indefinitely; Daily and Weekly repeat through the rest of each day they run.
        if ($spec.trigger -eq 'once') { $repeat = New-ScheduledTaskTrigger -Once -At $at -RepetitionInterval $interval }
        else { $repeat = New-ScheduledTaskTrigger -Once -At $at -RepetitionInterval $interval -RepetitionDuration (New-TimeSpan -Days 1) }
        $trigger.Repetition = $repeat.Repetition
    }
    # Runs as the dashboard's own Windows account; no password is stored. Startup tasks need S4U because nobody is signed in yet.
    $logon = if ($spec.trigger -eq 'startup') { 'S4U' } else { 'Interactive' }
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType $logon
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew
    try {
        Register-ScheduledTask -TaskName $item.name -TaskPath $item.path -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Description 'Created by Task Scheduler Dashboard' | Out-Null
    } catch {
        [Console]::Error.WriteLine($_.Exception.Message)
        throw 'Windows refused to create the task. Startup tasks need administrator rights.'
    }
    ConvertTo-Json -InputObject @{accepted=$true} -Compress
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
