$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $root
$pyinstaller = Join-Path $root ".venv\Scripts\pyinstaller.exe"
if (-not (Test-Path $pyinstaller)) {
  & (Join-Path $root ".venv\Scripts\python.exe") -m pip install pyinstaller --disable-pip-version-check
}
& $pyinstaller --noconfirm --clean --onefile --noconsole --name PersonalAIOS --distpath tools --workpath tmp\pyinstaller-build --specpath tmp tools\personal_ai_os_launcher.py
if ($LASTEXITCODE -ne 0) { throw "Launcher build failed" }
Write-Host "Built: $root\tools\PersonalAIOS.exe"
