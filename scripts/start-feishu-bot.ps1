param(
  [switch]$Background
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $root

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
  throw "Main Python environment is missing. Run scripts\bootstrap.ps1 first."
}
if (-not (Test-Path "config\local.json")) {
  throw "config\local.json is missing."
}

$logDir = Join-Path $root "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$pidFile = Join-Path $logDir "feishu-bot.pid"

if (Test-Path $pidFile) {
  $existingPid = Get-Content $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($existingPid -and (Get-Process -Id ([int]$existingPid) -ErrorAction SilentlyContinue)) {
    Write-Host "Feishu bot is already running with PID $existingPid."
    exit 0
  }
}

$arguments = @(
  "-m", "phase0_agent.cli", "bot", "run",
  "--config", "config\local.json"
)

if ($Background) {
  $process = Start-Process `
    -FilePath $python `
    -ArgumentList $arguments `
    -WorkingDirectory $root `
    -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $logDir "feishu-bot.stdout.log") `
    -RedirectStandardError (Join-Path $logDir "feishu-bot.stderr.log") `
    -PassThru
  Set-Content -LiteralPath $pidFile -Value $process.Id -Encoding ascii
  Write-Host "Feishu bot started in the background. PID: $($process.Id)"
} else {
  Set-Content -LiteralPath $pidFile -Value $PID -Encoding ascii
  try {
    & $python @arguments
  } finally {
    Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
  }
}
