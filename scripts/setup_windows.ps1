# One-time setup for a Windows compute machine (for example the Windows host laptop).
# Run in PowerShell from the cloned repository folder:
#   powershell -ExecutionPolicy Bypass -File scripts\setup_windows.ps1 -Records "D:\shared\records"
param(
    [Parameter(Mandatory = $true)][string]$Records,
    [string]$GameDir = ""
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "1/5 Checking Python and Git"
python --version
git --version

Write-Host "2/5 Writing config.json (results go to $Records)"
New-Item -ItemType Directory -Force -Path $Records | Out-Null
$config = @{ records = $Records; compute = "local" }
if ($GameDir) { $config.game_dir = $GameDir }
$config | ConvertTo-Json | Set-Content -Encoding UTF8 (Join-Path $Root "config.json")

Write-Host "3/5 Building the headless runner (downloads the runner source and the .NET SDK)"
python simulator\setup_headless.py --allow-unverified
if ($LASTEXITCODE -ne 0) { throw "Runner build failed. See .headless\build.log" }

Write-Host "4/5 Smoke test: two seeded fights"
python simulator\first_fight.py --smoke --fights 2
if ($LASTEXITCODE -ne 0) { throw "Smoke test failed." }

Write-Host "5/5 Keeping the laptop awake on power and starting the worker at logon"
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
$python = (Get-Command python).Source
$action = New-ScheduledTaskAction -Execute $python -Argument "simulator\worker.py" -WorkingDirectory $Root
$trigger = New-ScheduledTaskTrigger -AtLogOn
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 99 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "SpireAI Worker" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName "SpireAI Worker"
Write-Host "Done. The worker is running and will start again after each logon."
