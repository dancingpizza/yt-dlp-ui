"""Developer launcher using real local tools; Windows updater isn't used here."""
import sys
from pathlib import Path
import tkinter as tk

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from video_downloader.components import ComponentManager,ComponentPaths,ComponentError
from video_downloader.ui import App

class LocalMacTools(ComponentManager):
    def __init__(self):
        super().__init__(ROOT/'.venv'/'preview-state')
        self.paths=ComponentPaths(ROOT/'.venv/bin/yt-dlp',ROOT/'.venv/tools/ffmpeg',ROOT/'.venv/tools/ffprobe',ROOT/'.venv/tools/deno')

    def due(self): return False

    def ensure_ready(self,emit,cancel):
        for path in (self.paths.ytdlp,self.paths.ffmpeg,self.paths.deno):
            if not path.is_file(): raise ComponentError('Для теста на Mac сначала подготовьте локальные инструменты.')
        self.last_verified=self.paths
        return self.paths

    def current(self): return self.last_verified

if __name__=='__main__':
    root=tk.Tk()
    app=App(root,LocalMacTools())
    root.title('Videos YouTube — проверка на macOS')
    root.mainloop()
