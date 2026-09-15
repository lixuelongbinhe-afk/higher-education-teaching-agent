#ifndef AppVersion
#define AppVersion "0.1.0"
#endif

[Setup]
AppId={{B7B2B3E8-4A7F-4B90-8A1D-36D52E7D42A1}
AppName=Higher Education Teaching Agent
AppVersion={#AppVersion}
AppPublisher=HigherEducationTeachingAgent
DefaultDirName={localappdata}\Programs\HigherEducationTeachingAgent
DefaultGroupName=Higher Education Teaching Agent
OutputDir=..\..\release
OutputBaseFilename=HigherEducationTeachingAgent-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
Uninstallable=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
Source: "..\..\dist\HigherEducationTeachingAgent\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Higher Education Teaching Agent"; Filename: "{app}\HigherEducationTeachingAgent.exe"
Name: "{autodesktop}\Higher Education Teaching Agent"; Filename: "{app}\HigherEducationTeachingAgent.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\HigherEducationTeachingAgent.exe"; Description: "Launch Higher Education Teaching Agent"; Flags: nowait postinstall skipifsilent
