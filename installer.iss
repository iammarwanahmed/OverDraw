#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif

[Setup]
AppName=OverDraw
AppVersion={#MyAppVersion}
DefaultDirName={autopf}\OverDraw
DefaultGroupName=OverDraw
UninstallDisplayIcon={app}\OverDraw.exe
SetupIconFile=Icon.ico
Compression=lzma2
SolidCompression=yes
OutputDir=dist
OutputBaseFilename=OverDraw-Setup
PrivilegesRequired=lowest

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"

[Files]
Source: "dist\OverDraw\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "Icon.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\OverDraw"; Filename: "{app}\OverDraw.exe"; IconFilename: "{app}\Icon.ico"
Name: "{autodesktop}\OverDraw"; Filename: "{app}\OverDraw.exe"; IconFilename: "{app}\Icon.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\OverDraw.exe"; Description: "Launch OverDraw"; Flags: nowait postinstall skipifsilent
