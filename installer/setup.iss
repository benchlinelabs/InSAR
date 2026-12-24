#define MyAppName "Benchline InSAR & Risk"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Benchline"
#define MyAppExeName "InSAR.exe"

[Setup]
AppId={{6D21E7F9-4C83-4A51-A710-9F53B2C41889}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\Benchline\InSAR
DefaultGroupName={#MyAppName}
OutputDir=..\dist
OutputBaseFilename=InSAR-Setup-{#MyAppVersion}
SetupIconFile=..\insar_risk\static\assets\insar_app.ico
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Files]
Source: "..\dist\InSAR\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Abrir {#MyAppName}"; Flags: nowait postinstall skipifsilent
