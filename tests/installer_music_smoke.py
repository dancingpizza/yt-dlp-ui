"""Exercise the real interactive installer's music control on Windows."""
import ctypes
from ctypes import wintypes as w
from pathlib import Path
import subprocess
import time


def main():
    installer=Path('dist/Videos YouTube Setup.exe').resolve()
    if not installer.is_file(): raise RuntimeError('Installer missing')
    api=ctypes.WinDLL('user32',use_last_error=True)
    callback=ctypes.WINFUNCTYPE(w.BOOL,w.HWND,w.LPARAM)
    api.EnumWindows.argtypes=[callback,w.LPARAM]
    api.EnumChildWindows.argtypes=[w.HWND,callback,w.LPARAM]
    api.GetWindowTextW.argtypes=[w.HWND,w.LPWSTR,ctypes.c_int]
    api.PostMessageW.argtypes=[w.HWND,w.UINT,w.WPARAM,w.LPARAM]
    api.IsWindowVisible.argtypes=[w.HWND]

    def find(text):
        matches=[]
        def child(hwnd,_):
            value=ctypes.create_unicode_buffer(500)
            api.GetWindowTextW(hwnd,value,len(value))
            if value.value==text and api.IsWindowVisible(hwnd): matches.append(hwnd)
            return True
        visit=callback(child)
        def window(hwnd,_):
            api.EnumChildWindows(hwnd,visit,0)
            return True
        api.EnumWindows(callback(window),0)
        return matches[0] if matches else None

    def wait_button(text,seconds=15):
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            button=find(text)
            if button: return button
            time.sleep(.1)
        raise RuntimeError(f'Installer button missing: {text}')

    process=subprocess.Popen([str(installer),'/LANG=russian'])
    try:
        button=wait_button('Выключить музыку')
        api.PostMessageW(button,0x00F5,0,0)  # BM_CLICK
        button=wait_button('Включить музыку',3)
        api.PostMessageW(button,0x00F5,0,0)
        wait_button('Выключить музыку',3)
        api.PostMessageW(wait_button('Отмена'),0x00F5,0,0)
        # Inno may ask to confirm leaving the wizard before installation.
        deadline=time.monotonic()+10
        while process.poll() is None and time.monotonic()<deadline:
            yes=find('Да') or find('&Да')
            if yes: api.PostMessageW(yes,0x00F5,0,0)
            time.sleep(.1)
        code=process.wait(timeout=10)
        if code not in (0,2): raise RuntimeError(f'Cancelled installer exited with {code}')
        print('Installer music: visible mute control, off/on toggle and cancellation passed')
    finally:
        if process.poll() is None:
            subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],check=False)

if __name__=='__main__': main()
