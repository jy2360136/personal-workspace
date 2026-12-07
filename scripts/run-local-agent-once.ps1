param(
  [switch]$NoDialog
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $root
$exe = Join-Path $root ".venv\Scripts\personal-ai-os.exe"
$config = Join-Path $root "config\local.json"
$logDir = Join-Path $root "logs"
$resultPath = Join-Path $logDir "local-agent-run-result.json"
$lockPath = Join-Path $logDir "local-agent-run.lock"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

if (-not (Test-Path $exe)) { throw "Python environment is missing: $exe" }
if (-not (Test-Path $config)) { throw "Agent config is missing: $config" }

$lock = $null
try {
  $lock = [System.IO.File]::Open($lockPath, [System.IO.FileMode]::OpenOrCreate, [System.IO.FileAccess]::ReadWrite, [System.IO.FileShare]::None)
} catch {
  $message = "Local Agent 工具已经在运行，请不要重复启动。"
  if (-not $NoDialog) { Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.MessageBox]::Show($message, "Personal AI OS") | Out-Null }
  exit 2
}

$processed = 0
$failures = @()
$lastReport = $null
try {
  for ($index = 0; $index -lt 50; $index++) {
    $output = & $exe agent once --config $config --provider opencode-go 2>&1 | ForEach-Object { "$_" }
    $text = ($output -join "`n")
    Add-Content -LiteralPath (Join-Path $logDir ("agent-tool-{0}.log" -f (Get-Date -Format "yyyyMMdd"))) -Value ("[{0}]`n{1}`n" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $text) -Encoding utf8
    $jsonStart = $text.LastIndexOf("{")
    if ($jsonStart -lt 0) { throw "Agent 没有返回可解析结果。`n$text" }
    $jsonText = $text.Substring($jsonStart)
    $lastReport = $jsonText | ConvertFrom-Json
    if (-not $lastReport.claimed) { break }
    $processed += 1
    if (-not $lastReport.ok) {
      $failures += [string]$lastReport.error
      break
    }
  }

  $projectionStdout = Join-Path $logDir "projection.stdout.log"
  $projectionStderr = Join-Path $logDir "projection.stderr.log"
  $projectionProcess = Start-Process `
    -FilePath (Join-Path $root ".venv\Scripts\python.exe") `
    -ArgumentList @((Join-Path $root "scripts\rebuild-workbench-projections.py"), "--config", $config) `
    -WorkingDirectory $root `
    -WindowStyle Hidden `
    -Wait `
    -PassThru `
    -RedirectStandardOutput $projectionStdout `
    -RedirectStandardError $projectionStderr
  $projectionText = (Get-Content -LiteralPath $projectionStdout -Raw -ErrorAction SilentlyContinue) + "`n" + (Get-Content -LiteralPath $projectionStderr -Raw -ErrorAction SilentlyContinue)
  if ($projectionProcess.ExitCode -ne 0) { throw "Workbench projection rebuild failed: $projectionText" }
  Add-Content -LiteralPath (Join-Path $logDir ("agent-tool-{0}.log" -f (Get-Date -Format "yyyyMMdd"))) -Value $projectionText -Encoding utf8

  $status = if ($failures.Count -gt 0) { "failed" } elseif ($processed -gt 0) { "completed" } else { "idle" }
  $result = [ordered]@{
    ok = $failures.Count -eq 0
    status = $status
    processed = $processed
    failures = $failures
    message = if ($status -eq "completed") { "已处理 $processed 个任务，结果已回写飞书。" } elseif ($status -eq "failed") { "任务处理失败，请查看日志。" } else { "当前没有待处理任务。" }
    finished_at = (Get-Date).ToString("yyyy-MM-dd HH:mm:ss")
    last_report = $lastReport
  }
  $result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $resultPath -Encoding utf8

  if (-not $NoDialog) {
    Add-Type -AssemblyName System.Windows.Forms
    [System.Windows.Forms.MessageBox]::Show($result.message, "Personal AI OS") | Out-Null
  }
  exit $(if ($result.ok) { 0 } else { 1 })
} finally {
  if ($lock) { $lock.Dispose() }
  Remove-Item -LiteralPath $lockPath -Force -ErrorAction SilentlyContinue
}
