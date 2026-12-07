param(
  [string]$Server = "43.139.12.187",
  [string]$RemoteUser = "root",
  [string]$KeyPath = "$env:USERPROFILE\.ssh\jy_chan_tencent2",
  [string]$InstallDir = "/opt/personal-ai-os-bot"
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $root

if (-not (Test-Path $KeyPath)) {
  throw "SSH key not found: $KeyPath. Restore the Tencent Cloud private key before deployment."
}
$key = (Resolve-Path $KeyPath).Path
$required = @("config\local.json", ".env")
foreach ($path in $required) {
  if (-not (Test-Path $path)) { throw "Required deployment file is missing: $path" }
}

$envLines = Get-Content -LiteralPath (Join-Path $root ".env")
$appIdLine = $envLines | Where-Object { $_ -match '^FEISHU_APP_ID=' } | Select-Object -Last 1
$appSecretLine = $envLines | Where-Object { $_ -match '^FEISHU_APP_SECRET=' } | Select-Object -Last 1
$appIdValue = if ($appIdLine) { ($appIdLine -split '=', 2)[1].Trim() } else { "" }
$appSecretValue = if ($appSecretLine) { ($appSecretLine -split '=', 2)[1].Trim() } else { "" }
if (-not $appIdValue -or -not $appSecretValue) {
  throw "FEISHU_APP_ID and FEISHU_APP_SECRET must be configured in .env before cloud deployment."
}

& powershell -ExecutionPolicy Bypass -File scripts\package-feishu-bot.ps1
if ($LASTEXITCODE -ne 0) { throw "Packaging failed" }

$package = Join-Path $root "tmp\personal-ai-os-bot.tar.gz"
$remoteSuffix = [guid]::NewGuid().ToString('N')
$remotePackage = "/tmp/personal-ai-os-bot-$remoteSuffix.tar.gz"
$remoteConfig = "/tmp/personal-ai-os-bot-$remoteSuffix.config.json"
$remoteEnv = "/tmp/personal-ai-os-bot-$remoteSuffix.env"
$sshOptions = @("-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "StrictHostKeyChecking=accept-new", "-i", $key, "-o", "IdentitiesOnly=yes")

& scp @sshOptions $package "${RemoteUser}@${Server}:$remotePackage"
if ($LASTEXITCODE -ne 0) { throw "Package upload failed" }
& scp @sshOptions (Join-Path $root "config\local.json") "${RemoteUser}@${Server}:$remoteConfig"
if ($LASTEXITCODE -ne 0) { throw "Config upload failed" }
& scp @sshOptions (Join-Path $root ".env") "${RemoteUser}@${Server}:$remoteEnv"
if ($LASTEXITCODE -ne 0) { throw "Environment upload failed" }

$remoteScript = @"
set -euo pipefail
mkdir -p '$InstallDir'
tar -xzf '$remotePackage' -C '$InstallDir'
bash '$InstallDir/scripts/linux/install-feishu-bot.sh' '$remotePackage' '$remoteConfig' '$remoteEnv'
rm -f '$remotePackage' '$remoteConfig' '$remoteEnv'
systemctl is-active personal-ai-os-bot
"@
$remoteScript = $remoteScript.Replace("`r", "")
$remoteScript | & ssh @sshOptions "${RemoteUser}@${Server}" "tr -d '\r' | bash -s"
if ($LASTEXITCODE -ne 0) { throw "Remote bot deployment failed" }
Write-Host "Feishu bot deployed to ${RemoteUser}@${Server}:$InstallDir"
