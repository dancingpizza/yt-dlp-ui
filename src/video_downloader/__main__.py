import ctypes
import logging
from logging.handlers import RotatingFileHandler
import sys


def main():
    if sys.platform == 'win32':
        try:
            ctypes.WinDLL('user32').SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        except (OSError,AttributeError): pass
    from .paths import app_dir
    from .components import ComponentManager
    from .ui import App
    import tkinter as tk
    root=tk.Tk()
    try:
        folder=app_dir();folder.mkdir(parents=True,exist_ok=True)
        handler=RotatingFileHandler(folder/'diagnostics.log',maxBytes=256*1024,backupCount=1,encoding='utf-8')
        logging.basicConfig(level=logging.WARNING,handlers=[handler],format='%(asctime)s %(message)s')
        App(root,ComponentManager(folder))
        root.mainloop()
    except OSError:
        from tkinter import messagebox
        messagebox.showerror('Videos YouTube','Не удалось открыть папку приложения. Проверьте права доступа.',parent=root)
        root.destroy()

if __name__ == '__main__': main()
