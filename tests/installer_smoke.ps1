$ErrorActionPreference = 'Stop'
$setup = Join-Path $PWD 'dist\Videos YouTube Setup.exe'
if (!(Test-Path $setup)) { throw 'Installer executable is missing' }
$desktop = [Environment]::GetFolderPath('Desktop')
$programs = [Environment]::GetFolderPath('Programs')
$links = @((Join-Path $desktop 'Скачать видео.lnk'), (Join-Path $programs 'Скачать видео.lnk'))
foreach ($link in $links) {
    if (Test-Path $link) { throw "Test would overwrite an existing shortcut: $link" }
}
$temp = Join-Path ([IO.Path]::GetTempPath()) ([Guid]::NewGuid().ToString())
$app = Join-Path $temp 'Программа с пробелами'
New-Item -ItemType Directory -Path $temp | Out-Null
$uninstaller = Join-Path $app 'unins000.exe'
$videos = Join-Path $desktop 'Видео с Ютуба'
$createdVideos = !(Test-Path $videos)
New-Item -ItemType Directory -Path $videos -Force | Out-Null
$sentinel = Join-Path $videos ('installer-test-' + [Guid]::NewGuid().ToString() + '.txt')
Set-Content -Path $sentinel -Value 'Existing downloaded video must survive uninstall' -Encoding utf8
function Assert-InstalledApplication {
    $exe = Join-Path $app 'Videos YouTube.exe'
    if (!(Test-Path $exe)) { throw 'Installed executable is missing' }
    if ((Get-FileHash $exe).Hash -ne (Get-FileHash 'dist\Videos YouTube.exe').Hash) { throw 'Installed EXE differs from the built EXE' }
    $shell = New-Object -ComObject WScript.Shell
    foreach ($link in $links) {
        if (!(Test-Path $link)) { throw "Shortcut missing: $link" }
        $shortcut = $shell.CreateShortcut($link)
        if ($shortcut.TargetPath -ne $exe) {
            $explorer = New-Object -ComObject Shell.Application
            $item = $explorer.NameSpace([IO.Path]::GetDirectoryName($link)).ParseName([IO.Path]::GetFileName($link))
            $shellTarget = $item.GetLink.Path
            Write-Host "Shortcut diagnostics: link=$link; bytes=$((Get-Item $link).Length); WScript=$($shortcut.TargetPath); Shell=$shellTarget; expected=$exe"
            New-Item -ItemType Directory -Path 'dist/installer-diagnostics' -Force | Out-Null
            Copy-Item $link ('dist/installer-diagnostics/' + [IO.Path]::GetFileName([IO.Path]::GetDirectoryName($link)) + '.lnk')
            throw 'Wrong shortcut target'
        }
        if ($shortcut.WorkingDirectory -ne $app) { throw 'Wrong shortcut working directory' }
    }
    python tests/windows_smoke.py $exe
    if ($LASTEXITCODE -ne 0) { throw 'Installed application did not pass window smoke test' }
 }
try {
    $arguments = @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', ('/DIR="' + $app + '"'), ('/LOG="' + (Join-Path $temp 'install.log') + '"'))
    $process = Start-Process -FilePath $setup -ArgumentList $arguments -PassThru -Wait
    if ($process.ExitCode -ne 0) { throw "Installer exited with $($process.ExitCode)" }
    $exe = Join-Path $app 'Videos YouTube.exe'
    Assert-InstalledApplication
    # Reinstall in place: stable identity must keep working shortcuts and binary.
    $process = Start-Process -FilePath $setup -ArgumentList $arguments -PassThru -Wait
    if ($process.ExitCode -ne 0) { throw 'Reinstall failed' }
    Assert-InstalledApplication
    $process = Start-Process -FilePath $uninstaller -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -PassThru -Wait
    if ($process.ExitCode -ne 0) { throw 'Uninstall failed' }
    foreach ($link in $links) { if (Test-Path $link) { throw "Shortcut survived uninstall: $link" } }
    if (Test-Path $exe) { throw 'Executable survived uninstall' }
    if (!(Test-Path $sentinel)) { throw 'Uninstaller removed downloaded videos' }
    Write-Host 'Installer: installation, both shortcuts, launch, reinstall and uninstall passed; videos preserved'
}
finally {
    if (Test-Path $uninstaller) {
        Start-Process -FilePath $uninstaller -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART' -Wait
    }
    if (Test-Path $sentinel) { Remove-Item $sentinel }
    if ($createdVideos -and (Test-Path $videos) -and !(Get-ChildItem $videos)) { Remove-Item $videos }
    Remove-Item -Recurse -Force $temp
}
