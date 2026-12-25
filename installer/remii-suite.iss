; Inno Setup script for Remii Suite. Build with python\build\build.bat
; (or: iscc /DAppVersion=0.4.3 installer\remii-suite.iss after PyInstaller has run).
#ifndef AppVersion
  #define AppVersion "0.4.3"
#endif

[Setup]
AppId={{64EF3D98-8E5F-449C-B131-14491E9CD58F}
AppName=Remii Suite
AppVersion={#AppVersion}
AppPublisher=gour4v97
DefaultDirName={autopf}\Remii Suite
DefaultGroupName=Remii Suite
; Per-user install: no admin rights needed.
PrivilegesRequired=lowest
OutputBaseFilename=RemiiSuite-Setup-{#AppVersion}
OutputDir=Output
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\python\build\remii.ico
UninstallDisplayIcon={app}\remii.exe
CloseApplications=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Create desktop shortcut"; Flags: unchecked
Name: "autostart_remii"; Description: "Start Remii when I sign in"; Flags: unchecked

[Files]
Source: "..\python\dist\RemiiSuite\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Remii"; Filename: "{app}\remii.exe"
Name: "{autodesktop}\Remii"; Filename: "{app}\remii.exe"; Tasks: desktopicon

[Registry]
; Same Run-key entry Remii's own "autostart on" writes (name must match APP in remii.py).
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "remii-py"; ValueData: """{app}\remii.exe"""; Tasks: autostart_remii; Flags: uninsdeletevalue

[Run]
Filename: "{app}\remii.exe"; Description: "Launch Remii"; Flags: nowait postinstall skipifsilent
; In-app updates run this installer with /SILENT after closing Remii, so open it again.
Filename: "{app}\remii.exe"; Flags: nowait skipifnotsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM remii.exe /IM remii-cli.exe"; Flags: runhidden; RunOnceId: "KillRemiSuite"
