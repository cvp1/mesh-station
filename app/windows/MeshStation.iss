; Inno Setup script: MeshStation-Setup-<version>.exe (build.ps1 runs ISCC on it).
; Installs for the current user only: no administrator prompt.
#define AppName "Mesh Station"
#ifndef AppVersion
  #define AppVersion "0.2.0"
#endif

[Setup]
AppId={{B77B0CA8-19B1-456C-A4FC-29FF64ECAC74}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Mesh Station
AppPublisherURL=https://github.com/cvp1/mesh-station
DefaultDirName={localappdata}\Programs\Mesh Station
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist
OutputBaseFilename=MeshStation-Setup-{#AppVersion}
SetupIconFile=MeshStation.ico
UninstallDisplayIcon={app}\MeshStation.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Tasks]
Name: "startup"; Description: "Start with Windows (in the tray, so the node stays connected)"; Flags: checkedonce
Name: "desktopicon"; Description: "A desktop shortcut"; Flags: unchecked

[Files]
Source: "..\..\build\dist\MeshStation\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\{#AppName}"; Filename: "{app}\MeshStation.exe"
Name: "{userprograms}\{#AppName} (demo)"; Filename: "{app}\MeshStation.exe"; Parameters: "--demo --http-port 8741"; Comment: "Try it with a simulated node"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\MeshStation.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "MeshStation"; ValueData: """{app}\MeshStation.exe"" --hidden"; Tasks: startup; Flags: uninsdeletevalue

[Run]
Filename: "{app}\MeshStation.exe"; Description: "Open {#AppName} now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM MeshStation.exe"; Flags: runhidden; RunOnceId: "StopMeshStation"

; History and the picked node stay in %LOCALAPPDATA%\MeshStation after an uninstall,
; as a reinstall should find them.
