#define AppTitle "Видео с Ютуба"
#define AppExe "Videos YouTube.exe"

[Setup]
AppId={{83E723B5-6C1A-43B1-9122-284B5DDD8E57}
AppName={#AppTitle}
AppVersion=0.1.0
AppPublisher=Videos YouTube
DefaultDirName={localappdata}\Programs\VideosYouTube
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.22000
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableWelcomePage=yes
DisableReadyPage=no
AlwaysShowDirOnReadyPage=no
OutputDir=..\dist
OutputBaseFilename=Videos YouTube Setup
SetupIconFile=..\assets\app-icon.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
UninstallDisplayName={#AppTitle}

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Messages]
russian.FinishedHeadingLabel=Готово!
russian.FinishedLabel=Программа установлена. На рабочем столе и в меню «Пуск» появился ярлык «Скачать видео».%n%nЧтобы значок оставался внизу экрана: откройте программу, нажмите правой кнопкой мыши на её значок на панели задач и выберите «Закрепить на панели задач».

[Files]
Source: "..\assets\installer-music.wav"; Flags: dontcopy
Source: "..\dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userdesktop}\Скачать видео"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; AppUserModelID: "VideosYouTube.Downloader"
Name: "{userprograms}\Скачать видео"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; AppUserModelID: "VideosYouTube.Downloader"

[Run]
Filename: "{app}\{#AppExe}"; Description: "Открыть программу"; Flags: nowait postinstall skipifsilent

[Code]
var
  MusicButton: TNewButton;
  MusicFile: String;
  MusicEnabled: Boolean;

function PlayBackgroundSound(FileName: String; Module: THandle; Flags: Cardinal): Integer;
  external 'PlaySoundW@{sys}\winmm.dll stdcall delayload setuponly';
function StopBackgroundSound(FileName: THandle; Module: THandle; Flags: Cardinal): Integer;
  external 'PlaySoundW@{sys}\winmm.dll stdcall delayload setuponly';

procedure StopMusic;
begin
  try
    StopBackgroundSound(0, 0, 0);
  except
    Log('Installer music: unable to stop sound API');
  end;
end;

procedure ApplyMusicState;
begin
  if MusicEnabled then
  begin
    MusicButton.Caption := 'Выключить музыку';
    try
      { SND_FILENAME | SND_ASYNC | SND_LOOP | SND_NODEFAULT }
      if PlayBackgroundSound(MusicFile, 0, $0002000B) = 0 then
        Log('Installer music: playback unavailable; installation continues');
    except
      Log('Installer music: audio API unavailable; installation continues');
    end;
  end
  else
  begin
    StopMusic;
    MusicButton.Caption := 'Включить музыку';
  end;
end;

procedure ToggleMusic(Sender: TObject);
begin
  MusicEnabled := not MusicEnabled;
  ApplyMusicState;
end;

procedure InitializeWizard;
begin
  if WizardSilent then Exit;
  MusicButton := TNewButton.Create(WizardForm);
  MusicButton.Parent := WizardForm;
  MusicButton.Left := ScaleX(8);
  MusicButton.Top := WizardForm.CancelButton.Top;
  MusicButton.Width := ScaleX(160);
  MusicButton.Height := WizardForm.CancelButton.Height;
  MusicButton.Anchors := [akLeft, akBottom];
  MusicButton.OnClick := @ToggleMusic;
  try
    ExtractTemporaryFile('installer-music.wav');
    MusicFile := ExpandConstant('{tmp}\installer-music.wav');
    MusicEnabled := True;
    ApplyMusicState;
  except
    MusicButton.Caption := 'Музыка недоступна';
    MusicButton.Enabled := False;
    Log('Installer music: track unavailable; installation continues');
  end;
end;

procedure DeinitializeSetup;
begin
  if MusicFile <> '' then StopMusic;
end;
