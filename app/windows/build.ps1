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

# Smoke tests: the packaged app serves, and runs each kind of (simulated) node's bridge as its
# own child; and the MeshCore library is really inside (its bridge tries a real TCP connect).
$Exe = "build\dist\MeshStation\MeshStation.exe"
function Smoke($Kind, $Port) {
  $State = Join-Path $env:TEMP "meshstation-smoke-$Kind"
  $p = Start-Process -FilePath $Exe -ArgumentList "--demo","--kind",$Kind,"--no-tray","--no-window","--http-port",$Port,"--state-dir",$State -PassThru
  $ok = $false
  for ($i = 0; $i -lt 60; $i++) {
    Start-Sleep -Seconds 1
    try {
      $h = Invoke-RestMethod "http://127.0.0.1:$Port/healthz"
      if ($h.nodes.Count -gt 0 -and $h.nodes[0].connected -and $h.kind -eq $Kind) { $ok = $true; break }
    } catch { }
  }
  Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
  Get-Process MeshStation -ErrorAction SilentlyContinue | Stop-Process -Force
  if (-not $ok) {
    Get-Content (Join-Path $State "mesh-station.log") -ErrorAction SilentlyContinue | Select-Object -Last 40
    throw "smoke test: the packaged $Kind demo node did not connect"
  }
  Write-Host "smoke test: ok (the packaged $Kind demo node connected)"
}
Smoke "meshtastic" 18740
Smoke "meshcore" 18741

# The BBS on the demo node (2026-12-13): the packaged app loads addons.bbs and, on real Windows,
# makes its mail key and sealed mailbox in the state folder (bbs_seal's Windows path: the profile,
# no Unix modes). A key file there means the add-on started; none means it crashed at start.
$State = Join-Path $env:TEMP "meshstation-smoke-bbs"
$Conf = Join-Path $env:TEMP "meshstation-smoke-bbs.json"
Set-Content -Path $Conf -Value '{"bbs": {"name": "Smoke BBS"}}' -Encoding ascii
$p = Start-Process -FilePath $Exe -ArgumentList "--demo","--config",$Conf,"--no-tray","--no-window","--http-port","18742","--state-dir",$State -PassThru
$ok = $false
for ($i = 0; $i -lt 60; $i++) {
  Start-Sleep -Seconds 1
  if ((Test-Path (Join-Path $State "bbs-mail.key")) -and (Test-Path (Join-Path $State "bbs.sqlite"))) { $ok = $true; break }
}
$h = $null
try { $h = Invoke-RestMethod "http://127.0.0.1:18742/healthz" } catch { }
Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
Get-Process MeshStation -ErrorAction SilentlyContinue | Stop-Process -Force
if (-not $ok) {
  Get-Content (Join-Path $State "mesh-station.log") -ErrorAction SilentlyContinue | Select-Object -Last 40
  throw "smoke test: the packaged BBS did not make its key and mailbox"
}
Write-Host "smoke test: ok (the packaged BBS made its key and mailbox; healthz: $($h | ConvertTo-Json -Compress -Depth 4))"

$Out = Join-Path $env:TEMP "meshstation-mc-lib.txt"
$Bridge = (Resolve-Path "build\dist\MeshStation\_internal\meshcore_bridge.py").Path
$p = Start-Process -FilePath $Exe -ArgumentList "`"$Bridge`"","tcp:127.0.0.1:9" -RedirectStandardOutput $Out -PassThru -Wait
$line = Get-Content $Out -ErrorAction SilentlyContinue | Select-Object -First 1
Write-Host "meshcore bridge (packaged): $line"
if ($line -notmatch '"ev": "status"' -or $line -match "No module named") { throw "smoke test: the packaged MeshCore bridge did not run its library" }
Write-Host "smoke test: ok (the packaged MeshCore library ran)"

$Iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Iscc) { throw "Inno Setup 6 not found (choco install innosetup)" }
& $Iscc "/DAppVersion=$Version" app\windows\MeshStation.iss
if ($LASTEXITCODE) { throw "ISCC failed" }
Write-Host "built dist\MeshStation-Setup-$Version.exe"
