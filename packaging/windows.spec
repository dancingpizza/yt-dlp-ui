# Run on Windows: python -m PyInstaller packaging/windows.spec --clean
from pathlib import Path
root = Path(SPECPATH).parent
analysis = Analysis(
    [str(root / 'packaging' / 'entrypoint.py')],
    pathex=[str(root / 'src')],
    binaries=[],
    datas=[(str(root / 'THIRD_PARTY_NOTICES.md'), '.'), (str(root / 'assets' / 'app-icon-256.png'), 'assets')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz, analysis.scripts, analysis.binaries, analysis.datas,
    name='Videos YouTube', debug=False, bootloader_ignore_signals=False,
    strip=False, upx=False, console=False, icon=str(root / 'assets' / 'app-icon.ico'),
    disable_windowed_traceback=False,
)
