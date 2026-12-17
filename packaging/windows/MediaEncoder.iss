; Inno Setup script for the Windows installer. Built by scripts/package-app.sh:
;   iscc /DAppVersion=1.2.0 /DSourceDir=dist\Media Encoder /DOutDir=release-extra /DOutName=... MediaEncoder.iss
; Installs per user by default (no admin prompt); "Install for all users" is offered in the dialog.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\..\dist\Media Encoder"
#endif
#ifndef OutDir
  #define OutDir "..\..\release-extra"
#endif
#ifndef OutName
  #define OutName "Media-Encoder-Setup"
#endif
#ifndef IconFile
  #define IconFile "..\..\build\icon.ico"
#endif

[Setup]
AppId={{8C5B7F1E-5D2A-4B8E-9C3F-6A1D2E4F7B90}
AppName=Media Encoder
AppVersion={#AppVersion}
AppVerName=Media Encoder {#AppVersion}
AppPublisher=ShowReadyTools
AppPublisherURL=https://github.com/ShowReadyTools/media-encoder
AppSupportURL=https://github.com/ShowReadyTools/media-encoder/issues
AppUpdatesURL=https://github.com/ShowReadyTools/media-encoder/releases
DefaultDirName={autopf}\Media Encoder
DefaultGroupName=Media Encoder
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#OutDir}
OutputBaseFilename={#OutName}
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\Media Encoder.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
LicenseFile=..\..\LICENSE

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Media Encoder"; Filename: "{app}\Media Encoder.exe"
Name: "{autodesktop}\Media Encoder"; Filename: "{app}\Media Encoder.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Media Encoder.exe"; Description: "{cm:LaunchProgram,Media Encoder}"; Flags: nowait postinstall skipifsilent

[InstallDelete]
; a new version replaces the old program files completely (settings in %APPDATA% are kept)
Type: filesandordirs; Name: "{app}\_internal"
