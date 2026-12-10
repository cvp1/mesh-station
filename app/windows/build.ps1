# Build Mesh Station for Windows: build\dist\MeshStation\ (the app) and
# dist\MeshStation-Setup-<version>.exe (the installer). Run from anywhere:
#   powershell -ExecutionPolicy Bypass -File app\windows\build.ps1
# Needs Python 3.12+ (x64) on PATH and Inno Setup 6 (choco install innosetup).
$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root
$Version = (Select-String -Path pyproject.toml -Pattern '^version = "(.+)"').Matches[0].Groups[1].Value

if (-not (Test-Path build\venv\Scripts\python.exe)) { python -m venv build\venv }
$Py = "build\venv\Scripts\python.exe"
& $Py -m pip install -q --upgrade pip
& $Py -m pip install -q -r requirements.txt pyinstaller pystray pillow
if ($LASTEXITCODE) { throw "pip failed" }

& $Py app\windows\make_icon.py
& $Py -m PyInstaller --noconfirm --distpath build\dist --workpath build\work app\windows\MeshStation.spec
if ($LASTEXITCODE) { throw "PyInstaller failed" }

# Smoke test: the packaged app serves, and runs the (simulated) node's bridge as its own child.
$Exe = "build\dist\MeshStation\MeshStation.exe"
$State = Join-Path $env:TEMP "meshstation-smoke"
$p = Start-Process -FilePath $Exe -ArgumentList "--demo","--no-tray","--no-window","--http-port","18740","--state-dir",$State -PassThru
$ok = $false
for ($i = 0; $i -lt 60; $i++) {
  Start-Sleep -Seconds 1
  try {
    $h = Invoke-RestMethod http://127.0.0.1:18740/healthz
    if ($h.nodes.Count -gt 0 -and $h.nodes[0].connected) { $ok = $true; break }
  } catch { }
}
Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
Get-Process MeshStation -ErrorAction SilentlyContinue | Stop-Process -Force
if (-not $ok) {
  Get-Content (Join-Path $State "mesh-station.log") -ErrorAction SilentlyContinue | Select-Object -Last 40
  throw "smoke test: the packaged app's demo node did not connect"
}
Write-Host "smoke test: ok (the packaged demo node connected)"

$Iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Iscc) { throw "Inno Setup 6 not found (choco install innosetup)" }
& $Iscc "/DAppVersion=$Version" app\windows\MeshStation.iss
if ($LASTEXITCODE) { throw "ISCC failed" }
Write-Host "built dist\MeshStation-Setup-$Version.exe"
