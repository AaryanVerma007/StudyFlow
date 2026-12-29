# Run as the signed-in student. No administrator credentials or Windows service needed.
param([ValidateSet('Enable','Disable','Status')][string]$Action='Enable')
$ErrorActionPreference = 'Stop'
$name = 'StudyFlow Desktop Reminders'
$python = Join-Path $PSScriptRoot '.venv\Scripts\pythonw.exe'
$worker = Join-Path $PSScriptRoot 'reminder_worker.py'
$argument = '"' + $worker + '"'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$entry = Get-ScheduledTask -TaskName $name -TaskPath '\' -ErrorAction SilentlyContinue
if ($entry -and ($entry.Actions[0].Execute -ne $python -or $entry.Actions[0].Arguments -ne $argument)) {
    throw 'Another StudyFlow installation owns this task. Disable it from that installation first.'
}
if ($Action -eq 'Disable') {
    if ($entry) {
        Stop-ScheduledTask -InputObject $entry
        Unregister-ScheduledTask -InputObject $entry -Confirm:$false
    }
    Write-Output 'StudyFlow desktop reminders disabled.'
    return
}
if ($Action -eq 'Enable') {
    if (!(Test-Path -LiteralPath $python) -or !(Test-Path -LiteralPath $worker)) {
        throw 'Create the StudyFlow virtual environment and install its dependencies first.'
    }
    if (!$entry) {
        $job = New-ScheduledTaskAction -Execute $python -Argument $argument -WorkingDirectory $PSScriptRoot
        $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
        $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
        $options = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 5 -RestartInterval (New-TimeSpan -Minutes 1)
        Register-ScheduledTask -TaskName $name -TaskPath '\' -Action $job -Trigger $trigger -Principal $principal -Settings $options -Description 'Display StudyFlow assignment reminders with a short tone when signed in, including when the app is closed.' | Out-Null
    }
    Start-ScheduledTask -TaskName $name -TaskPath '\'
    Start-Sleep -Seconds 2
}
Get-ScheduledTask -TaskName $name -TaskPath '\' | Select-Object TaskName,State
