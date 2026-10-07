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
Source: "..\dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{userdesktop}\Скачать видео"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; AppUserModelID: "VideosYouTube.Downloader"
Name: "{userprograms}\Скачать видео"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"; AppUserModelID: "VideosYouTube.Downloader"

[Run]
Filename: "{app}\{#AppExe}"; Description: "Открыть программу"; Flags: nowait postinstall skipifsilent
