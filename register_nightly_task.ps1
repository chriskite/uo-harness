# Registers (or updates) the daily 04:00 "uo-harness nightly review" scheduled task: harness\nightly_review.py
# (docs/NOTES.md "Nightly sim review"). Runs as the current user, non-elevated, only while logged on.
# pythonw.exe (next to the python.exe on PATH, or $env:UO_PY) so no console window ever pops over the game.
# No -StartWhenAvailable: a missed 04:00 is not run at logon in the middle of play; the next night's window (meta
# nightly_review_until, up to 7 days back) covers the gap.
$python = $env:UO_PY
if (-not $python) {
    $python = (Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue |
        Where-Object { $_.Source -notlike '*\WindowsApps\*' } | Select-Object -First 1).Source
}
if (-not $python) { throw 'python.exe (3.13) not found on PATH; set UO_PY' }
$py = Join-Path (Split-Path -Parent $python) 'pythonw.exe'
if (-not (Test-Path $py)) { throw "pythonw.exe not found next to $python" }
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$action = New-ScheduledTaskAction -Execute $py -Argument "`"$root\harness\nightly_review.py`"" -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Daily -At 4am
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Hours 8)
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName "uo-harness nightly review" -Action $action -Trigger $trigger -Settings $settings `
    -Principal $principal -Force | Out-Null
Get-ScheduledTask -TaskName "uo-harness nightly review" | Get-ScheduledTaskInfo | Format-List TaskName, NextRunTime, LastRunTime, LastTaskResult
