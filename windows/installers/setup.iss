; The two embedded role installers retain their own paths, checks and uninstallers.
#ifndef ServerDigest
  #error Compile both validated roles with windows.installer_build first.
#endif
#ifndef ClientDigest
  #error Compile both validated roles with windows.installer_build first.
#endif

[Setup]
AppId=KidOnTrack.Setup
AppName=KidOnTrack
AppVersion=0.9.0-rc1
AppPublisher=KidOnTrack
PrivilegesRequired=lowest
ArchitecturesAllowed=x64os
MinVersion=10.0.19045
CreateAppDir=no
Uninstallable=no
DisableProgramGroupPage=yes
DisableReadyPage=no
CloseApplications=no
RestartApplications=no
SetupMutex=Local\KidOnTrack.Setup
LicenseFile=..\..\out\server\LICENSE
OutputDir=..\..\out\installers
OutputBaseFilename=KidOnTrack-Setup-0.9RC1-x64-unsigned
Compression=none
WizardStyle=modern
ShowLanguageDialog=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "nl"; MessagesFile: "compiler:Languages\Dutch.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[CustomMessages]
en.Choice=What will this PC do?
fr.Choice=Comment allez-vous utiliser ce PC ?
nl.Choice=Waarvoor gebruikt u deze pc?
de.Choice=Wie möchten Sie diesen PC nutzen?
en.Detail=The server stores family data. The client opens KidOnTrack.
fr.Detail=Le serveur conserve les données familiales. Le client ouvre KidOnTrack.
nl.Detail=De server bewaart de gezinsgegevens. De client opent KidOnTrack.
de.Detail=Der Server speichert die Familiendaten. Der Client öffnet KidOnTrack.
en.Guidance=Choose both for your first PC. For another PC, choose the client and ask a parent for the trusted HTTPS address. The client needs WebView2.
fr.Guidance=Sur le premier PC, choisissez les deux. Sur un autre PC, choisissez le client et demandez l’adresse HTTPS de confiance à un parent. Le client nécessite WebView2.
nl.Guidance=Kies beide op de eerste pc. Kies op een andere pc de client en vraag een ouder om het vertrouwde HTTPS-adres. De client vereist WebView2.
de.Guidance=Wählen Sie auf dem ersten PC beides. Auf einem weiteren PC wählen Sie den Client und fragen einen Elternteil nach der vertrauenswürdigen HTTPS-Adresse. Der Client benötigt WebView2.
en.Both=Server and client on this PC
fr.Both=Serveur et client sur ce PC
nl.Both=Server en client op deze pc
de.Both=Server und Client auf diesem PC
en.Server=Server only
fr.Server=Serveur uniquement
nl.Server=Alleen de server
de.Server=Nur Server
en.Client=Client only
fr.Client=Client uniquement
nl.Client=Alleen de client
de.Client=Nur Client
en.Existing=A selected program is already installed. Close it and use its Windows uninstall entry before reinstalling. Back up your family data first.
fr.Existing=Un programme choisi est déjà installé. Sauvegardez vos données, fermez le programme puis désinstallez-le dans Windows avant de le réinstaller.
nl.Existing=Een gekozen programma is al geïnstalleerd. Maak een back-up, sluit het programma en verwijder het via Windows voordat u het opnieuw installeert.
de.Existing=Ein ausgewähltes Programm ist bereits installiert. Sichern Sie Ihre Daten, schließen Sie es und deinstallieren Sie es vor der Neuinstallation in Windows.
en.Failed=Installation failed. Close the program and check the package and installation directory. Keep your family profile.
fr.Failed=Échec de l’installation. Fermez le programme et vérifiez le paquet et le dossier d’installation. Conservez votre profil familial.
nl.Failed=Installatie mislukt. Sluit het programma en controleer het pakket en de installatiemap. Bewaar uw gezinsprofiel.
de.Failed=Installation fehlgeschlagen. Schließen Sie das Programm und prüfen Sie Paket und Installationsordner. Behalten Sie das Familienprofil.
en.Partial=The server is installed. The client failed. Close setup and retry with Client only.
fr.Partial=Le serveur est installé. L’installation du client a échoué. Fermez cet assistant et réessayez avec « Client uniquement ».
nl.Partial=De server is geïnstalleerd. De client is mislukt. Sluit de installatie en probeer het opnieuw met Alleen de client.
de.Partial=Der Server ist installiert. Die Clientinstallation ist fehlgeschlagen. Schließen Sie den Assistenten und wählen Sie danach Nur Client.
en.StartServer=Open KidOnTrack Server to set up or start HTTPS
fr.StartServer=Ouvrir KidOnTrack Server pour configurer ou démarrer HTTPS
nl.StartServer=KidOnTrack Server openen om HTTPS in te stellen of te starten
de.StartServer=KidOnTrack Server öffnen und HTTPS einrichten oder starten
en.StartClient=Open KidOnTrack Client
fr.StartClient=Ouvrir KidOnTrack Client
nl.StartClient=KidOnTrack Client openen
de.StartClient=KidOnTrack Client öffnen
en.Next=Open Server first if installed. Verify the HTTPS certificate before connecting. Find the installed apps in the Start menu.
fr.Next=Ouvrez d’abord le serveur s’il est installé. Vérifiez le certificat HTTPS avant de vous connecter. Retrouvez les applications dans le menu Démarrer.
nl.Next=Open eerst de server als deze is geïnstalleerd. Controleer het HTTPS-certificaat voordat u verbinding maakt. U vindt de apps in het menu Start.
de.Next=Öffnen Sie zuerst den Server, falls installiert. Prüfen Sie vor der Verbindung das HTTPS-Zertifikat. Die Programme finden Sie im Startmenü.

[Files]
Source: "..\..\out\installers\KidOnTrack-Server-0.9RC1-x64-unsigned.exe"; DestName: "Server.exe"; Flags: dontcopy
Source: "..\..\out\installers\KidOnTrack-Client-0.9RC1-x64-unsigned.exe"; DestName: "Client.exe"; Flags: dontcopy

[Run]
Filename: "{localappdata}\Programs\KidOnTrack\Server\KidOnTrack.Server.exe"; Description: "{cm:StartServer}"; Flags: postinstall unchecked nowait skipifsilent; Check: OpenServer
Filename: "{localappdata}\Programs\KidOnTrack\Client\KidOnTrack.Client.exe"; Description: "{cm:StartClient}"; Flags: postinstall unchecked nowait skipifsilent; Check: OpenClient

[Code]
var
  Choice: TInputOptionWizardPage;
  Requested: String;

procedure InitializeWizard;
begin
  Choice := CreateInputOptionPage(wpLicense, CustomMessage('Choice'),
    CustomMessage('Detail'), CustomMessage('Guidance'), True, False);
  Choice.Add(CustomMessage('Both'));
  Choice.Add(CustomMessage('Server'));
  Choice.Add(CustomMessage('Client'));
  Requested := Lowercase(ExpandConstant('{param:KOTROLE|}'));
  Choice.SelectedValueIndex := 0;
  if Requested = 'server' then Choice.SelectedValueIndex := 1;
  if Requested = 'client' then Choice.SelectedValueIndex := 2;
end;

function OpenServer(): Boolean;
begin
  Result := Choice.SelectedValueIndex <> 2;
end;

function OpenClient(): Boolean;
begin
  { With both roles, start only the server until HTTPS is trusted. }
  Result := Choice.SelectedValueIndex = 2;
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo,
  MemoTypeInfo, MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  case Choice.SelectedValueIndex of
    0: Result := CustomMessage('Both');
    1: Result := CustomMessage('Server');
    2: Result := CustomMessage('Client');
  end;
  Result := Result + NewLine + NewLine + CustomMessage('Next');
end;

function Existing(Role: String): Boolean;
var
  Path: String;
begin
  Path := ExpandConstant('{localappdata}\Programs\KidOnTrack\') + Role;
  Result := DirExists(Path) or FileExists(Path) or CheckForMutexes('Local\KidOnTrack.' + Role);
end;

function InstallRole(Role, Digest: String): Boolean;
var
  Path: String;
  ExitCode: Integer;
begin
  Result := False;
  try
    ExtractTemporaryFile(Role + '.exe');
    Path := ExpandConstant('{tmp}\') + Role + '.exe';
    if CompareText(GetSHA256OfFile(Path), Digest) <> 0 then Exit;
    if Exec(Path, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /LANG=' + ActiveLanguage,
        ExpandConstant('{tmp}'), SW_HIDE, ewWaitUntilTerminated, ExitCode) then
      Result := ExitCode = 0;
  except
    Result := False;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  WantServer, WantClient: Boolean;
begin
  Result := CustomMessage('Failed');
  if (WizardSilent or (Requested <> '')) and (Requested <> 'server') and
      (Requested <> 'client') and (Requested <> 'both') then Exit;
  if (Choice.SelectedValueIndex < 0) or (Choice.SelectedValueIndex > 2) then Exit;
  WantServer := Choice.SelectedValueIndex <> 2;
  WantClient := Choice.SelectedValueIndex <> 1;
  if (WantServer and Existing('Server')) or (WantClient and Existing('Client')) then begin
    Result := CustomMessage('Existing');
    Exit;
  end;
  if WantServer then
    if not InstallRole('Server', '{#ServerDigest}') then Exit;
  if WantClient then
    if not InstallRole('Client', '{#ClientDigest}') then begin
      if WantServer then Result := CustomMessage('Partial');
      Exit;
    end;
  Result := '';
end;
