"""Verify the real packaged Windows executable opens a window and exits."""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def main(executable=None):
    api=ctypes.WinDLL('user32',use_last_error=True)
    api.FindWindowW.argtypes=[wintypes.LPCWSTR,wintypes.LPCWSTR]
    api.FindWindowW.restype=wintypes.HWND
    api.PostMessageW.argtypes=[wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM]
    with tempfile.TemporaryDirectory() as folder:
        env=dict(os.environ,LOCALAPPDATA=folder)
        process=subprocess.Popen([str(Path(executable or 'dist/Videos YouTube.exe').resolve())],env=env)
        try:
            deadline=time.monotonic()+30
            window=None
            while time.monotonic()<deadline and process.poll() is None:
                window=api.FindWindowW(None,'Videos YouTube')
                if window: break
                time.sleep(.1)
            if not window: raise RuntimeError('Packaged application did not open its window')
            api.WaitForInputIdle.argtypes=[wintypes.HANDLE,wintypes.DWORD]
            if api.WaitForInputIdle(wintypes.HANDLE(process._handle),15000) != 0:
                raise RuntimeError('Packaged application did not enter its GUI loop')
            api.PostMessageW(window,0x0010,0,0)  # WM_CLOSE; exercises cancellation too
            code=process.wait(timeout=60)
            if code != 0: raise RuntimeError(f'Application exited with {code}')
            print('Packaged Windows window: opened and closed successfully')
        finally:
            if process.poll() is None:
                subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],check=False)

if __name__ == '__main__': main(sys.argv[1] if len(sys.argv)>1 else None)
