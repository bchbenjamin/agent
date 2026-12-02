param([Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9._-]{1,80}$')][string]$NodeId)
$ErrorActionPreference = 'Stop'
$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
if ($principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Run in a non-elevated PowerShell session.' }
$repo = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$base = Join-Path $env:LOCALAPPDATA 'HermesWindowsWorker'
$tokenFile = Join-Path $base 'node-token'
if (Test-Path $base) { throw 'Existing worker directory preserved. Uninstall or upgrade explicitly.' }
$ip = (& tailscale ip -4 | Select-Object -First 1).Trim()
if ($LASTEXITCODE -ne 0 -or $ip -notmatch '^100\.') { throw 'Connect Tailscale first.' }
$null = New-Item -ItemType Directory -Path $base
& icacls $base /inheritance:r /grant:r "*$($identity.User.Value):(OI)(CI)F" '*S-1-5-18:(OI)(CI)F' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not secure the worker directory.' }
# Copy actual directories, not Git symlink aliases (Windows Git may store links as text).
foreach ($package in @('node-agent','control-plane')) {
    $dest = Join-Path $base ($package.Replace('-','_'))
    Copy-Item (Join-Path $repo $package) $dest -Recurse
}
& py -3 -m venv (Join-Path $base '.venv')
if ($LASTEXITCODE -ne 0) { throw 'Python venv failed.' }
$python = Join-Path $base '.venv/Scripts/python.exe'
& $python -m pip install 'httpx>=0.27,<1' 'pywinauto>=0.6.9,<0.7' 'Pillow>=10,<13'
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
$secret = Read-Host 'Node credential issued locally on the Pi' -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secret)
try {
    $value = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr)
    if ($value -notmatch '^pai_node_[A-Za-z0-9_-]{40,100}$') { throw 'Invalid node credential.' }
    [IO.File]::WriteAllText($tokenFile, $value, [Text.UTF8Encoding]::new($false))
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr)
    Remove-Variable value -ErrorAction SilentlyContinue
}
$pending = Join-Path $base 'pending-results'
$null = New-Item -ItemType Directory -Path $pending
$env:PAI_NODE_PENDING_DIR = $pending
$env:PAI_TAILSCALE_IP = $ip
Push-Location $base
try {
    & $python -m node_agent.windows_worker --node-id $NodeId --token-file $tokenFile --heartbeat-only
    if ($LASTEXITCODE -ne 0) { throw 'Heartbeat failed; no execution task registered.' }
} finally { Pop-Location }
$action = New-ScheduledTaskAction -Execute $python -Argument "-m node_agent.windows_worker --node-id $NodeId --token-file `"$tokenFile`" --tailscale-ip $ip" -WorkingDirectory $base
# Use a user logon task; never request highest privileges or a service in Session 0.
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $identity.Name
$taskPrincipal = New-ScheduledTaskPrincipal -UserId $identity.Name -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName "HermesWorker-$NodeId" -Action $action -Trigger $trigger -Principal $taskPrincipal -Settings $settings | Out-Null
Start-ScheduledTask -TaskName "HermesWorker-$NodeId"
Write-Host 'Windows worker scheduled at logon. Check the control-plane inventory before sending work.'
