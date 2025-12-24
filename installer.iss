; LardBlood AppLuncher Setup Script
#define AppName "LardBlood AppLuncher"
#define AppVersion "1.0"
#define AppPublisher "LardBlood"
#define AppExeName "main.exe" 

[Setup]
; IMPORTANT: The AppId matches your existing ID to detect the installation
AppId={{206FC73B-26F6-4A18-AAB4-0C77E26C010E}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
AllowNoIcons=yes
PrivilegesRequired=admin
OutputDir=.
OutputBaseFilename=LardBloodAppLuncher_Setup
SetupIconFile=LardBloodAppLuncher.ico
Compression=lzma
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "startup"; Description: "Run {#AppName} at Windows startup"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "dist\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LardBloodAppLuncher.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\main\{#AppExeName}"; WorkingDir: "{app}\main"; IconFilename: "{app}\LardBloodAppLuncher.ico"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\main\{#AppExeName}"; WorkingDir: "{app}\main"; Tasks: desktopicon; IconFilename: "{app}\LardBloodAppLuncher.ico"
Name: "{userstartup}\{#AppName}"; Filename: "{app}\main\{#AppExeName}"; WorkingDir: "{app}\main"; Tasks: startup; IconFilename: "{app}\LardBloodAppLuncher.ico"

[Run]
Filename: "{app}\main\{#AppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(AppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\LardBloodAppLuncher"

[Code]
// Logic to show Repair/Remove options if app is already installed
var
  MaintenancePage: TInputOptionWizardPage;

function InitializeSetup(): Boolean;
var
  V: Integer;
  UninstallString: String;
  ResultCode: Integer;
begin
  Result := True;
  // Check if the App is already installed in the Registry
  if RegQueryStringValue(HKLM, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{A0F8F6E7-626A-415C-AA72-3094BDCAD8F1}_is1', 'UninstallString', UninstallString) then
  begin
    // Create a simple selection box for Repair or Remove
    V := MsgBox('LardBlood AppLuncher is already installed.' #13#10 #13#10 +
                'Select "Yes" to REPAIR (reinstall) the application.' #13#10 +
                'Select "No" to REMOVE (uninstall) the existing version.', 
                mbConfirmation, MB_YESNOCANCEL);

    if V = IDYES then
    begin
      // User chose Repair: Continue with setup normally to overwrite files
      Result := True;
    end
    else if V = IDNO then
    begin
      // User chose Remove: Run the uninstaller and then exit the setup
      UninstallString := RemoveQuotes(UninstallString);
      if Exec(UninstallString, '/SILENT', '', SW_SHOW, ewWaitUntilTerminated, ResultCode) then
      begin
        MsgBox('Application successfully removed.', mbInformation, MB_OK);
      end;
      Result := False; // Stop the current installer
    end
    else
    begin
      // User cancelled
      Result := False;
    end;
  end;
end;