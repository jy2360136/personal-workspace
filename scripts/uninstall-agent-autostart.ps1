param(
  [string]$ShortcutName = "Personal AI OS.lnk"
)
$ErrorActionPreference = "Stop"
$startup = [Environment]::GetFolderPath("Startup")
$shortcutPath = Join-Path $startup $ShortcutName
if (Test-Path $shortcutPath) { Remove-Item -LiteralPath $shortcutPath -Force }
Write-Host "Removed startup shortcut if it existed: $shortcutPath"
