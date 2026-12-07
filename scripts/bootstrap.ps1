param(
  [switch]$SkipFeishuLogin,
  [switch]$SkipLocalASR
)

$ErrorActionPreference = "Stop"
Set-Location (Resolve-Path (Join-Path $PSScriptRoot ".."))

function Require-Command([string]$Name) {
  if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
    throw "Missing required command: $Name"
  }
}

Require-Command node
Require-Command npm
Require-Command python

Write-Host "[1/5] Installing Feishu CLI package..."
npm install --no-fund --no-audit
if ($LASTEXITCODE -ne 0) { throw "npm install failed" }

Write-Host "[2/5] Preparing Python environment..."
if (-not (Test-Path ".venv\Scripts\python.exe")) {
  python -m venv .venv
  if ($LASTEXITCODE -ne 0) { throw "python -m venv failed" }
}
$python = Join-Path (Get-Location) ".venv\Scripts\python.exe"
& $python -m pip install -e . --no-deps --disable-pip-version-check
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

if (-not $SkipLocalASR) {
  Write-Host "[3/5] Installing local Qwen3-ASR environment and model..."
  & powershell -ExecutionPolicy Bypass -File scripts\setup-qwen3-asr.ps1
  if ($LASTEXITCODE -ne 0) { throw "Local Qwen3-ASR setup failed" }
} else {
  Write-Host "[3/5] Skipped local Qwen3-ASR. Set video.asr_provider to mock or openai-compatible before processing subtitles."
}

Write-Host "[4/5] Preparing local configuration..."
if (-not (Test-Path ".env")) {
  Copy-Item ".env.example" ".env"
  Write-Host "Created .env. Fill OPENCODE_GO_API_KEY before processing records."
}
if (-not (Test-Path "config\local.json")) {
  Copy-Item "config\example.json" "config\local.json"
  Write-Host "Created config\local.json. Replace the Base token, table id, and field names."
}

if (-not $SkipFeishuLogin) {
  Write-Host "[5/5] Connecting Feishu CLI..."
  & ".venv\Scripts\personal-ai-os.exe" connect
  if ($LASTEXITCODE -ne 0) { throw "Feishu connection failed" }
} else {
  Write-Host "[5/5] Skipped Feishu login."
}

Write-Host ""
Write-Host "Setup complete."
Write-Host "Next: edit .env and config\local.json, then run:"
Write-Host "  .\.venv\Scripts\personal-ai-os.exe doctor"
Write-Host "  .\.venv\Scripts\personal-ai-os.exe sync --config config\local.json --dry-run"
Write-Host "  .\.venv\Scripts\personal-ai-os.exe sync --config config\local.json"
