param([Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9._-]{1,80}$')][string]$NodeId,
      [switch]$Unregister)
$ErrorActionPreference = 'Stop'
$name = "HermesWorker-$NodeId"
$task = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if (-not $task) { Write-Host 'Worker task not found.'; return }
Stop-ScheduledTask -TaskName $name
if ($Unregister) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false
    Write-Host 'Task unregistered; revoke the node credential on the control plane separately. Local files preserved.'
} else {
    Disable-ScheduledTask -TaskName $name | Out-Null
    Write-Host 'Worker stopped and disabled. Re-enable explicitly to resume.'
}
