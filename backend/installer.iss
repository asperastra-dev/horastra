; Inno Setup recipe, needs Inno Setup 6.7 or newer. Build the app first: pyinstaller desktop.spec
; Then run: ISCC installer.iss

#define AppName "Horastra"
#define AppExe AppName + ".exe"
#define AppVersion GetStringFileInfo("dist\" + AppName + "\" + AppExe, "ProductVersion")

[Setup]
; Never change the id: a new version finds the installed one by it
AppId={{FE89EB7A-0D46-4ECF-B42F-A129ED9CE3ED}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Asperastra
VersionInfoVersion={#AppVersion}
; Asks to accept it. An update does not show this page, the app itself asks when the license is new
LicenseFile=..\LICENSE
; For the current user only, so no administrator rights are needed
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#AppName}
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=dist
OutputBaseFilename=Horastra-Setup-{#AppVersion}
SetupIconFile=assets\icon.ico
; Windows shows the version next to the name itself
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppExe}
WizardStyle=modern dynamic
Compression=lzma2
SolidCompression=yes

[Tasks]
Name: desktopicon; Description: "Create a &desktop shortcut"

[InstallDelete]
; Files that the new version no longer has must not stay
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\{#AppName}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Icons]
; The id joins the shortcut with the taskbar button and the notifications, see windows_desktop.py
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "{#AppName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "{#AppName}"; Tasks: desktopicon

[Run]
; A copy started from the source code may still be open
Filename: "{app}\{#AppExe}"; Parameters: "--replace"; Description: "Start {#AppName}"; Flags: nowait postinstall skipifsilent
; The app has started this setup to update itself, see desktop.py
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: IsUpdate

[Code]
const
  RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';
  ApprovedKey = 'Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run';
  WebViewKey = 'Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  WebViewPage = 'https://developer.microsoft.com/microsoft-edge/webview2/';

var
  DeletesData: Boolean;

function IsUpdate: Boolean;
begin
  Result := ExpandConstant('{param:RELAUNCH|0}') = '1';
end;

function RunApp(Flag: String): Boolean;
var
  Code: Integer;
  Path: String;
begin
  Path := ExpandConstant('{app}\{#AppExe}');
  Result := FileExists(Path) and Exec(Path, Flag, '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

{ The app hides next to the clock when its window is closed, so it has to be asked to quit }
procedure QuitApp;
var
  I: Integer;
begin
  if not RunApp('--quit') then
    Exit;
  for I := 1 to 50 do
  begin
    if not CheckForMutexes('{#AppName}') then
      Break;
    Sleep(200);
  end;
end;

function HasWebView: Boolean;
var
  Version: String;
begin
  Result :=
    (RegQueryStringValue(HKLM32, 'SOFTWARE\' + WebViewKey, 'pv', Version) or
     RegQueryStringValue(HKCU, 'Software\' + WebViewKey, 'pv', Version)) and
    (Version <> '') and (Version <> '0.0.0.0');
end;

function InitializeSetup: Boolean;
var
  Code: Integer;
begin
  Result := True;
  if not HasWebView and (SuppressibleMsgBox(
    '{#AppName} shows its window with Microsoft Edge WebView2, which this computer does not have.' + #13#10#13#10 +
    'Open its download page? You can go on with this setup meanwhile.',
    mbConfirmation, MB_YESNO, IDNO) = IDYES) then
    ShellExec('open', WebViewPage, '', '', SW_SHOWNORMAL, ewNoWait, Code);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  QuitApp;
  Result := '';
end;

{ Only if Windows starts this copy, and not one from the source code }
procedure RemoveAutostart;
var
  Command: String;
begin
  if RegQueryStringValue(HKCU, RunKey, '{#AppName}', Command) and
    (Pos(Lowercase(ExpandConstant('{app}\')), Lowercase(Command)) > 0) then
  begin
    RegDeleteValue(HKCU, RunKey, '{#AppName}');
    RegDeleteValue(HKCU, ApprovedKey, '{#AppName}');
  end;
end;

procedure DeleteData;
var
  I: Integer;
begin
  { The page of the window lets go of its files a moment after the app has quit }
  for I := 1 to 10 do
  begin
    if DelTree(ExpandConstant('{localappdata}\{#AppName}'), True, True, True) then
      Break;
    Sleep(500);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
  begin
    QuitApp;
    RemoveAutostart;
    DeletesData := SuppressibleMsgBox(
      'Also delete your tasks, settings and saved API keys?' + #13#10#13#10 +
      'Choose No to keep them for the next time you install {#AppName}.',
      mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES;
    if DeletesData then
      RunApp('--delete-keys');
  end;
  if (CurUninstallStep = usPostUninstall) and DeletesData then
    DeleteData;
end;
