[Setup]
AppName=OverDraw
AppVersion=1.0.0
DefaultDirName={autopf}\OverDraw
DefaultGroupName=OverDraw
UninstallDisplayIcon={app}\OverDraw.exe
SetupIconFile=icon.ico
Compression=lzma2
SolidCompression=yes
OutputDir=dist
OutputBaseFilename=OverDraw-Setup
PrivilegesRequired=lowest

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"

[Files]
Source: "dist\OverDraw\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "icon.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\OverDraw"; Filename: "{app}\OverDraw.exe"; IconFilename: "{app}\icon.ico"
Name: "{autodesktop}\OverDraw"; Filename: "{app}\OverDraw.exe"; IconFilename: "{app}\icon.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\OverDraw.exe"; Description: "Launch OverDraw"; Flags: nowait postinstall skipifsilent