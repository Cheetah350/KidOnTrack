; Shared RC1 per-user installer policy. No runtime/profile data is installed.
; Compile only from the audited, separate out/server and out/client publish trees.
#ifndef ValidatedPublish
  #error Run windows.installer_build with an explicitly trusted local compiler.
#endif

[Setup]
AppId=KidOnTrack.{#Role}
AppName=KidOnTrack {#Role}
AppVersion=0.9.0-rc1
AppPublisher=KidOnTrack
DefaultDirName={localappdata}\Programs\KidOnTrack\{#Role}
DisableDirPage=yes
UsePreviousAppDir=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
MinVersion=10.0.19045
AppMutex=Local\KidOnTrack.{#Role}
SetupMutex=Local\KidOnTrack.{#Role}.Setup
CloseApplications=no
RestartApplications=no
LicenseFile=..\..\out\{#RoleDir}\LICENSE
UninstallDisplayIcon={app}\KidOnTrack.{#Role}.exe
OutputDir=..\..\out\installers
OutputBaseFilename=KidOnTrack-{#Role}-0.9RC1-x64-unsigned
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "nl"; MessagesFile: "compiler:Languages\Dutch.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[CustomMessages]
en.FixedPath=The installation directory is fixed to keep program files separate from family data.
fr.FixedPath=Le dossier d'installation est fixe afin de séparer les programmes des données familiales.
nl.FixedPath=De installatiemap is vast om programma's en gezinsgegevens gescheiden te houden.
de.FixedPath=Der Installationsordner ist festgelegt, damit Programm- und Familiendaten getrennt bleiben.
en.ExistingPath=Close and uninstall the previous program first. Keep the family profile and backups. If the program directory remains, inspect it before removing an empty directory.
fr.ExistingPath=Fermez et désinstallez d'abord l'ancien programme. Conservez le profil familial et les sauvegardes. Si le dossier du programme subsiste, vérifiez-le avant de supprimer un dossier vide.
nl.ExistingPath=Sluit en verwijder eerst het vorige programma. Bewaar het gezinsprofiel en de back-ups. Controleer een overgebleven programmamap voordat u een lege map verwijdert.
de.ExistingPath=Beenden und deinstallieren Sie zuerst das alte Programm. Behalten Sie das Familienprofil und die Sicherungen. Prüfen Sie einen verbleibenden Programmordner, bevor Sie einen leeren Ordner löschen.

[Files]
Source: "..\..\out\{#RoleDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\KidOnTrack {#Role}"; Filename: "{app}\KidOnTrack.{#Role}.exe"; WorkingDir: "{app}"

[Code]
function FixedProgramPath(): String;
begin
  Result := ExpandConstant('{localappdata}\Programs\KidOnTrack\{#Role}');
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if CompareText(ExpandConstant('{app}'), FixedProgramPath()) <> 0 then
    Result := CustomMessage('FixedPath')
  else if DirExists(FixedProgramPath()) or FileExists(FixedProgramPath()) then
    Result := CustomMessage('ExistingPath');
end;

function InitializeUninstall(): Boolean;
begin
  Result := CompareText(ExpandConstant('{app}'), FixedProgramPath()) = 0;
  if not Result then
    MsgBox(CustomMessage('FixedPath'), mbError, MB_OK);
end;

#ifdef ServerRole
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Command: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    { Only remove the exact autostart command written by this installed server.
      Do not remove a portable installation's command or any other Run value. }
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run',
      'KidOnTrack.Server', Command) then
      if CompareText(Command, '"' + FixedProgramPath() + '\KidOnTrack.Server.exe"') = 0 then
        RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'KidOnTrack.Server');
  end;
end;
#endif
