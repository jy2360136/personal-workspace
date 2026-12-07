param(
  [switch]$ForceDownload
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $root

$envDir = Join-Path $root "data\envs\qwen3-asr"
$modelDir = Join-Path $root "data\models\Qwen3-ASR-1.7B"
$python = Join-Path $envDir "Scripts\python.exe"
if (-not (Test-Path $python)) {
  $python = Join-Path $envDir "bin\python"
}

if (-not (Test-Path $python)) {
  Write-Host "[1/4] Creating isolated Python 3.11 environment..."
  if (Get-Command py -ErrorAction SilentlyContinue) {
    & py -3.11 -m venv $envDir
  } elseif (Get-Command python -ErrorAction SilentlyContinue) {
    & python -m venv $envDir
  } else {
    throw "Python 3.11 is required but neither py nor python is available."
  }
  if ($LASTEXITCODE -ne 0) { throw "Failed to create the Qwen3-ASR environment." }
  $python = Join-Path $envDir "Scripts\python.exe"
} else {
  Write-Host "[1/4] Reusing isolated environment: $envDir"
}

Write-Host "[2/4] Installing CUDA PyTorch and Qwen3-ASR dependencies..."
& $python -m pip install --upgrade pip setuptools wheel --disable-pip-version-check
if ($LASTEXITCODE -ne 0) { throw "Failed to update pip." }
& $python -m pip install --index-url https://download.pytorch.org/whl/cu128 torch torchaudio torchvision
if ($LASTEXITCODE -ne 0) { throw "Failed to install CUDA PyTorch." }
& $python -m pip install "qwen-asr==0.0.6" "transformers==4.57.6" accelerate psutil
if ($LASTEXITCODE -ne 0) { throw "Failed to install Qwen3-ASR dependencies." }

Write-Host "[3/4] Downloading Qwen3-ASR-1.7B if needed..."
$modelReady = Test-Path (Join-Path $modelDir "config.json")
if ($ForceDownload -or -not $modelReady) {
  New-Item -ItemType Directory -Force -Path $modelDir | Out-Null
  $downloadScript = Join-Path $root "tmp\download-qwen3-asr.py"
  @"
from huggingface_hub import snapshot_download
snapshot_download(repo_id='Qwen/Qwen3-ASR-1.7B', local_dir=r'$modelDir')
"@ | Set-Content -LiteralPath $downloadScript -Encoding utf8
  try {
    & $python -m pip install huggingface-hub --disable-pip-version-check
    if ($LASTEXITCODE -ne 0) { throw "Failed to install huggingface-hub." }
    & $python $downloadScript
    if ($LASTEXITCODE -ne 0) { throw "Failed to download Qwen3-ASR-1.7B." }
  } finally {
    Remove-Item -LiteralPath $downloadScript -Force -ErrorAction SilentlyContinue
  }
} else {
  Write-Host "Model already present: $modelDir"
}

Write-Host "[4/4] Verifying CUDA and model files..."
& $python -c "import torch, transformers; from qwen_asr import Qwen3ASRModel; assert torch.cuda.is_available(), 'CUDA is not available'; print(torch.__version__, torch.cuda.get_device_name(0), transformers.__version__)"
if ($LASTEXITCODE -ne 0) { throw "Qwen3-ASR verification failed." }
if (-not (Test-Path (Join-Path $modelDir "config.json"))) { throw "Model config.json is missing." }

Write-Host "Qwen3-ASR local environment is ready."
Write-Host "Python: $python"
Write-Host "Model:  $modelDir"
