import ctypes
import logging
from logging.handlers import RotatingFileHandler
import sys


def main():
    if sys.platform == 'win32':
        try:
            shell=ctypes.WinDLL('shell32')
            shell.SetCurrentProcessExplicitAppUserModelID.argtypes=[ctypes.c_wchar_p]
            shell.SetCurrentProcessExplicitAppUserModelID('VideosYouTube.Downloader')
        except (OSError,AttributeError): pass
        try:
            ctypes.WinDLL('user32').SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except (OSError,AttributeError): pass
    from .paths import app_dir
    from .components import ComponentManager, ComponentError, component_lock, macos_tools
    from .ui import App
    from .updater import Updates
    import tkinter as tk
    root=tk.Tk()
    try:
        folder=app_dir();folder.mkdir(parents=True,exist_ok=True)
        handler=RotatingFileHandler(folder/'diagnostics.log',maxBytes=256*1024,backupCount=1,encoding='utf-8')
        logging.basicConfig(level=logging.WARNING,handlers=[handler],format='%(asctime)s %(message)s')
        with component_lock(folder / 'session'):
            tools = macos_tools() if sys.platform == 'darwin' else None
            App(root,ComponentManager(folder, tools=tools))
            updates = Updates(folder)
            root.mainloop()
            updates.finish()
    except ComponentError as exc:
        from tkinter import messagebox
        messagebox.showinfo('Videos YouTube',str(exc),parent=root)
        root.destroy()
    except OSError:
        from tkinter import messagebox
        messagebox.showerror('Videos YouTube','Не удалось открыть папку приложения. Проверьте права доступа.',parent=root)
        root.destroy()

if __name__ == '__main__': main()
