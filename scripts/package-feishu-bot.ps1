param(
  [string]$OutputPath = "tmp\personal-ai-os-bot.tar.gz"
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $root
$output = if ([System.IO.Path]::IsPathRooted($OutputPath)) { $OutputPath } else { Join-Path $root $OutputPath }
New-Item -ItemType Directory -Force -Path (Split-Path $output -Parent) | Out-Null
if (Test-Path $output) { Remove-Item -LiteralPath $output -Force }

$tar = Get-Command tar -ErrorAction Stop
& $tar.Source -czf $output `
  --exclude='*/__pycache__' `
  --exclude='*.pyc' `
  --exclude='*.egg-info' `
  backend `
  pyproject.toml `
  package.json `
  package-lock.json `
  scripts/linux
if ($LASTEXITCODE -ne 0) { throw "tar packaging failed" }
Write-Host "Created bot package: $output"
