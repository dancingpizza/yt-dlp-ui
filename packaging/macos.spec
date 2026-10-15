from pathlib import Path

root = Path(SPECPATH).parent
analysis = Analysis(
    [str(root / 'packaging' / 'entrypoint.py')],
    pathex=[str(root / 'src')],
    binaries=[],
    datas=[(str(root / 'THIRD_PARTY_NOTICES.md'), '.'),
           (str(root / 'assets' / 'app-icon-256.png'), 'assets')],
    hiddenimports=[], hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=[], noarchive=False,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz, analysis.scripts, [], exclude_binaries=True,
    name='Videos YouTube', debug=False, bootloader_ignore_signals=False,
    strip=False, upx=False, console=False, target_arch='arm64',
    codesign_identity=None, entitlements_file=None,
)
collection = COLLECT(exe, analysis.binaries, analysis.datas,
                     strip=False, upx=False, name='Videos YouTube')
app = BUNDLE(
    collection, name='Videos YouTube.app',
    icon=str(root / 'assets' / 'app-icon.icns'),
    bundle_identifier='app.videosyoutube.downloader',
    info_plist={
        'CFBundleDisplayName': 'Видео с Ютуба',
        'CFBundleShortVersionString': '0.1.0',
        'LSMinimumSystemVersion': '11.0',
        'NSHighResolutionCapable': True,
        'NSDesktopFolderUsageDescription': 'Сохраняем скачанные видео в папку «Видео с Ютуба» на рабочем столе.',
    },
)
