"""Exercise the real interactive installer's music control on Windows."""
import ctypes
import json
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
    api.GetClassNameW.argtypes=[w.HWND,w.LPWSTR,ctypes.c_int]

    def describe(hwnd):
        value=ctypes.create_unicode_buffer(500)
        kind=ctypes.create_unicode_buffer(100)
        api.GetWindowTextW(hwnd,value,len(value))
        api.GetClassNameW(hwnd,kind,len(kind))
        return {'handle':hwnd,'text':value.value,'class':kind.value,
                'visible':bool(api.IsWindowVisible(hwnd))}

    def diagnose():
        allowed=owned_pids()
        windows=[]
        def window(hwnd,_):
            pid=w.DWORD()
            api.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
            if pid.value in allowed:
                item=describe(hwnd);item['children']=[]
                def child(handle,_):
                    item['children'].append(describe(handle));return True
                api.EnumChildWindows(hwnd,callback(child),0)
                windows.append(item)
            return True
        api.EnumWindows(callback(window),0)
        print('Owned installer windows: '+json.dumps(windows,ensure_ascii=True),flush=True)

    api.GetWindowThreadProcessId.argtypes=[w.HWND,ctypes.POINTER(w.DWORD)]
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    class ProcessEntry(ctypes.Structure):
        _fields_=[('size',w.DWORD),('usage',w.DWORD),('pid',w.DWORD),
                  ('heap',ctypes.c_size_t),('module',w.DWORD),('threads',w.DWORD),
                  ('parent',w.DWORD),('priority',w.LONG),('flags',w.DWORD),('exe',w.WCHAR*260)]
    kernel.CreateToolhelp32Snapshot.argtypes=[w.DWORD,w.DWORD]
    kernel.CreateToolhelp32Snapshot.restype=w.HANDLE
    for name in ('Process32FirstW','Process32NextW'):
        function=getattr(kernel,name)
        function.argtypes=[w.HANDLE,ctypes.POINTER(ProcessEntry)]
        function.restype=w.BOOL
    kernel.CloseHandle.argtypes=[w.HANDLE]

    def owned_pids():
        snapshot=kernel.CreateToolhelp32Snapshot(2,0)
        if snapshot==ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        parents={}
        entry=ProcessEntry();entry.size=ctypes.sizeof(entry)
        try:
            more=kernel.Process32FirstW(snapshot,ctypes.byref(entry))
            while more:
                parents[entry.pid]=entry.parent
                more=kernel.Process32NextW(snapshot,ctypes.byref(entry))
        finally: kernel.CloseHandle(snapshot)
        allowed={process.pid}
        while True:
            children={pid for pid,parent in parents.items() if parent in allowed}
            if children.issubset(allowed): return allowed
            allowed.update(children)

    def find(text):
        matches=[]
        allowed=owned_pids()
        def child(hwnd,_):
            value=ctypes.create_unicode_buffer(500)
            api.GetWindowTextW(hwnd,value,len(value))
            if value.value==text and api.IsWindowVisible(hwnd): matches.append(hwnd)
            return True
        visit=callback(child)
        def window(hwnd,_):
            pid=w.DWORD()
            api.GetWindowThreadProcessId(hwnd,ctypes.byref(pid))
            if pid.value in allowed: api.EnumChildWindows(hwnd,visit,0)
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
            # Native message-box buttons follow the Windows display language.
            yes=find('Да') or find('&Да') or find('Yes') or find('&Yes')
            if yes: api.PostMessageW(yes,0x00F5,0,0)
            time.sleep(.1)
        if process.poll() is None: diagnose()
        code=process.wait(timeout=10)
        if code not in (0,2): raise RuntimeError(f'Cancelled installer exited with {code}')
        print('Installer music: visible mute control, off/on toggle and cancellation passed')
    finally:
        if process.poll() is None:
            subprocess.run(['taskkill','/PID',str(process.pid),'/T','/F'],check=False)

if __name__=='__main__': main()
