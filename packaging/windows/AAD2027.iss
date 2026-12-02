; Installateur Windows d'AAD2027 (Inno Setup 6).
; Appelé par build_windows.ps1 :  ISCC /DAppVersion=x.y.z /DRoot=<projet> AAD2027.iss
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef Root
  #define Root "..\.."
#endif

[Setup]
AppId={{6F3E2B1A-AAD2-4027-9C55-EA7B0E2027AA}
AppName=AAD2027
AppVersion={#AppVersion}
AppPublisher=eatyone
AppPublisherURL=https://github.com/eatyone/AAD2027
DefaultDirName={autopf}\AAD2027
DefaultGroupName=AAD2027
DisableProgramGroupPage=yes
; installation pour l'utilisateur, sans droits administrateur (au choix à l'écran)
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#Root}\dist
OutputBaseFilename=AAD2027-{#AppVersion}-windows-x64-setup
SetupIconFile={#Root}\packaging\AAD2027.ico
UninstallDisplayIcon={app}\AAD2027.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ChangesAssociations=yes

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#Root}\dist\AAD2027\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\AAD2027"; Filename: "{app}\AAD2027.exe"
Name: "{autodesktop}\AAD2027"; Filename: "{app}\AAD2027.exe"; Tasks: desktopicon

[Registry]
; les fichiers .AAD (et les anciens .eatyone) s'ouvrent avec AAD2027
Root: HKA; Subkey: "Software\Classes\.aad"; ValueType: string; ValueName: ""; ValueData: "AAD2027.Projet"; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\.eatyone"; ValueType: string; ValueName: ""; ValueData: "AAD2027.Projet"; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\AAD2027.Projet"; ValueType: string; ValueName: ""; ValueData: "Projet AAD2027"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\AAD2027.Projet\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\AAD2027.exe,0"
Root: HKA; Subkey: "Software\Classes\AAD2027.Projet\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\AAD2027.exe"" ""%1"""

[Run]
Filename: "{app}\AAD2027.exe"; Description: "{cm:LaunchProgram,AAD2027}"; Flags: nowait postinstall skipifsilent
