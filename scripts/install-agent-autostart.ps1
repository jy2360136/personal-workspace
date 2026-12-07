param(
  [string]$ShortcutName = "Personal AI OS.lnk"
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$exe = Join-Path $root "tools\PersonalAIOS.exe"
if (-not (Test-Path $exe)) { throw "Launcher not found: $exe" }

$startup = [Environment]::GetFolderPath("Startup")
if (-not $startup) { throw "Cannot resolve Windows Startup folder." }
New-Item -ItemType Directory -Force -Path $startup | Out-Null
$shortcutPath = Join-Path $startup $ShortcutName
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $exe
$shortcut.WorkingDirectory = $root
$shortcut.IconLocation = $exe
$shortcut.Description = "Run Personal AI OS local Agent for pending Feishu tasks."
$shortcut.Save()
Write-Host "Installed startup shortcut: $shortcutPath"
