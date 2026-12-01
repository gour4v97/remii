; Inno Setup script for Remi Suite. Build with python\build\build.bat
; (or: iscc /DAppVersion=0.4.0 installer\remi-suite.iss after PyInstaller has run).
#ifndef AppVersion
  #define AppVersion "0.4.0"
#endif

[Setup]
AppId={{64EF3D98-8E5F-449C-B131-14491E9CD58F}
AppName=Remi Suite
AppVersion={#AppVersion}
AppPublisher=gour4v97
DefaultDirName={autopf}\Remi Suite
DefaultGroupName=Remi Suite
; Per-user install: no admin rights needed.
PrivilegesRequired=lowest
OutputBaseFilename=RemiSuite-Setup-{#AppVersion}
OutputDir=Output
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\python\build\remi.ico
UninstallDisplayIcon={app}\remi.exe
CloseApplications=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Create desktop shortcut"; Flags: unchecked
Name: "autostart_remi"; Description: "Start Remi when I sign in"; Flags: unchecked

[Files]
Source: "..\python\dist\RemiSuite\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Remi"; Filename: "{app}\remi.exe"
Name: "{autodesktop}\Remi"; Filename: "{app}\remi.exe"; Tasks: desktopicon

[Registry]
; Same Run-key entry Remi's own "autostart on" writes (name must match APP in remi.py).
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "remi-py"; ValueData: """{app}\remi.exe"""; Tasks: autostart_remi; Flags: uninsdeletevalue

[Run]
Filename: "{app}\remi.exe"; Description: "Launch Remi"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM remi.exe /IM remi-cli.exe"; Flags: runhidden; RunOnceId: "KillRemiSuite"
