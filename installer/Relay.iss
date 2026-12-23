; Relay per-user Windows installer; does not collect credentials or start forwarding.
#define AppVersion "0.4.2"
[Setup]
AppId={{D36CB002-0D6A-43C2-B239-500C337F59EA}
AppName=Relay
AppVersion={#AppVersion}
AppPublisher=Relay
DefaultDirName={localappdata}\Programs\Relay
DefaultGroupName=Relay
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
OutputDir=..\release-installer
OutputBaseFilename=Relay-Setup-x64
SetupIconFile=..\relay.ico
UninstallDisplayIcon={app}\Relay.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=no
VersionInfoVersion=0.4.2.0
UninstallDisplayName=Relay
AppPublisherURL=https://github.com/ritretto/relay-desktop
AppSupportURL=https://github.com/ritretto/relay-desktop/issues
AppUpdatesURL=https://github.com/ritretto/relay-desktop/releases

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Files]
Source: "..\dist\Relay.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.ru.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Relay"; Filename: "{app}\Relay.exe"
Name: "{group}\Relay (offline demo)"; Filename: "{app}\Relay.exe"; Parameters: "--demo --lang=en"
Name: "{autodesktop}\Relay"; Filename: "{app}\Relay.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Relay.exe"; Description: "{cm:LaunchProgram,Relay}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var CommandLine, InstalledExe: String;
begin
  if CurUninstallStep=usUninstall then begin
    InstalledExe := Lowercase('"' + ExpandConstant('{app}\Relay.exe') + '"');
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'RelayDesktop', CommandLine) then begin
      if (Pos(InstalledExe, Lowercase(CommandLine))=1) or (Lowercase(CommandLine)=Lowercase(ExpandConstant('{app}\Relay.exe'))) or (Pos(Lowercase(ExpandConstant('{app}\Relay.exe'))+' ',Lowercase(CommandLine))=1) then
        RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'RelayDesktop');
    end;
  end;
end;
