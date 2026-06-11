param(
    [int]$Hour = 18,
    [int]$Minute = 0,
    [ValidateSet("Daily", "AtLogon")]
    [string]$TriggerType = "Daily"
)

$ErrorActionPreference = "Stop"
$TaskName = "R6DnsFinderAuto"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BatPath = Join-Path $ScriptDir "run_auto_dns.bat"

if (-not (Test-Path $BatPath)) {
    Write-Error "run_auto_dns.bat not found at $BatPath"
}

$Action = New-ScheduledTaskAction -Execute $BatPath -WorkingDirectory $ScriptDir
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

if ($TriggerType -eq "AtLogon") {
    $Trigger = New-ScheduledTaskTrigger -AtLogon
} else {
    $Trigger = New-ScheduledTaskTrigger -Daily -At ([datetime]::Today.AddHours($Hour).AddMinutes($Minute))
}

$Principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -RunLevel Highest -LogonType Interactive

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Principal $Principal -Force | Out-Null

Write-Host "Scheduled task '$TaskName' registered."
Write-Host "  Action: $BatPath"
Write-Host "  Trigger: $TriggerType"
if ($TriggerType -eq "Daily") {
    Write-Host "  Time: $($Hour.ToString('00')):$($Minute.ToString('00'))"
}
Write-Host ""
Write-Host "To run manually: schtasks /Run /TN $TaskName"
Write-Host "To remove: schtasks /Delete /TN $TaskName /F"
