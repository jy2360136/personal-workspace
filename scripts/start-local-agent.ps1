param(
  [switch]$Background
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $root
$exe = Join-Path $root ".venv\Scripts\personal-ai-os.exe"
if (-not (Test-Path $exe)) { throw "Main Python environment is missing." }
if (-not (Test-Path "config\local.json")) { throw "config\local.json is missing." }

$logDir = Join-Path $root "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$pidFile = Join-Path $logDir "local-agent.pid"

if (Test-Path $pidFile) {
  $existingPid = Get-Content $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($existingPid -and (Get-Process -Id ([int]$existingPid) -ErrorAction SilentlyContinue)) {
    Write-Host "Local Agent is already running with PID $existingPid."
    exit 0
  }
}

$arguments = @(
  "agent", "run",
  "--config", "config\local.json",
  "--provider", "opencode-go",
  "--interval", "15"
)

if ($Background) {
  $process = Start-Process `
    -FilePath $exe `
    -ArgumentList $arguments `
    -WorkingDirectory $root `
    -WindowStyle Hidden `
    -RedirectStandardOutput (Join-Path $logDir "local-agent.stdout.log") `
    -RedirectStandardError (Join-Path $logDir "local-agent.stderr.log") `
    -PassThru
  Set-Content -LiteralPath $pidFile -Value $process.Id -Encoding ascii
  Write-Host "Local Agent started in the background. PID: $($process.Id)"
} else {
  Set-Content -LiteralPath $pidFile -Value $PID -Encoding ascii
  try {
    & $exe @arguments
  } finally {
    Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
  }
}
