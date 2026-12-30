[Setup]
AppId=hello
AppName=hello
AppVersion=1.0.0
AppPublisher=HanaHamamato
DefaultDirName={autopf}\hello
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
OutputDir=dist
OutputBaseFilename=hello-setup
UninstallDisplayIcon={app}\hello.exe
ArchitecturesInstallIn64BitMode=x64compatible
SolidCompression=yes
WizardStyle=modern
SetupIconFile=icon.ico

[Tasks]
Name: "desktopicon"; Description: "Make a desktop shortcut"

[Files]
Source: "dist\hello.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\hello"; Filename: "{app}\hello.exe"
Name: "{autodesktop}\hello"; Filename: "{app}\hello.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\hello.exe"; Description: "Open it now"; Flags: nowait postinstall skipifsilent
