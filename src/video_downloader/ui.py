import logging
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path
import tkinter as tk
from tkinter import font, ttk, messagebox
from .login import open_login
from .state import load_state, save_state
from .messages import friendly_error
from .components import Cancelled, ComponentManager
from .downloads import inspect_video, download_video, validate_url, select_audio_track
from .errors import VideoError
from .paths import desktop_dir
from .ui_state import ViewState

UPDATE_TEXT = 'Обновляем компоненты.\nПожалуйста, подождите — обычно это занимает несколько минут.'


class App:
    def __init__(self, root: tk.Tk, manager: ComponentManager):
        self.root, self.manager = root, manager
        self.state = ViewState()
        self.components = None
        self.video = None
        self.result = None
        self.events = queue.Queue()
        self.cancel = threading.Event()
        self.worker = None
        self.closing = False
        self.next_check = 0.0
        self.destination = None
        self.login_settings = manager.root / 'login.json'
        self.profile = manager.root / 'youtube-firefox'
        self.use_login = load_state(self.login_settings).get('enabled') is True
        self._build()
        root.protocol('WM_DELETE_WINDOW',self.close)
        root.after(50,self._poll)
        root.after(100,self._prepare)
        root.after(60000,self._daily_check)

    def _build(self):
        root=self.root
        root.title('Videos YouTube')
        asset_root=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parents[2]))
        icon_path=asset_root/'assets'/'app-icon-256.png'
        if icon_path.is_file():
            self.icon=tk.PhotoImage(file=str(icon_path))
            root.iconphoto(True,self.icon)
        if sys.platform == 'win32':
            # Keep the full form readable on displays whose DPI leaves little room.
            native_scaling=float(root.tk.call('tk','scaling'))
            fit_scaling=max(96/72,(root.winfo_screenheight()-100)/700*96/72)
            root.tk.call('tk','scaling',min(native_scaling,fit_scaling))
        scale=max(1.0,float(root.tk.call('tk','scaling')) * 72 / 96) if sys.platform == 'win32' else 1.0
        available_width=max(650,root.winfo_screenwidth()-80)
        available_height=max(560,root.winfo_screenheight()-100)
        root.geometry(f'{min(int(760*scale),available_width)}x{min(int(610*scale),available_height)}')
        root.minsize(min(int(650*scale),available_width),min(int(560*scale),available_height))
        self.available_height=available_height
        family='Segoe UI' if sys.platform == 'win32' else 'Helvetica'
        for name in ('TkDefaultFont','TkTextFont','TkMenuFont','TkHeadingFont'):
            font.nametofont(name).configure(family=family,size=14)
        style=ttk.Style(root)
        if 'clam' in style.theme_names(): style.theme_use('clam')
        style.configure('.',font=(family,14))
        style.configure('TFrame',background='#f5f7fa')
        style.configure('TLabel',background='#f5f7fa',foreground='#192735')
        style.configure('Title.TLabel',font=(family,23,'bold'))
        style.configure('Hint.TLabel',font=(family,14),foreground='#45566a')
        style.configure('TButton',padding=(18,12))
        style.configure('Main.TButton',font=(family,16,'bold'),background='#1764af',foreground='white',padding=(24,14))
        style.map('Main.TButton',background=[('disabled','#d1d8e0'),('active','#124d89')],foreground=[('disabled','#52606f')])
        style.configure('TCombobox',padding=8)
        style.configure('Horizontal.TProgressbar',background='#1764af',troughcolor='#dce4ed')
        outer=ttk.Frame(root,padding=(28,12) if available_height<800 else 28)
        outer.pack(fill='both',expand=True)
        outer.columnconfigure(0,weight=1)
        ttk.Label(outer,text='Скачать видео',style='Title.TLabel').grid(row=0,column=0,sticky='w')
        self.login = ttk.Button(outer, command=self._login)
        self.login.grid(row=0, column=0, sticky='e')
        self.hint=ttk.Label(outer,text='Скопируйте ссылку на видео и вставьте сюда',style='Hint.TLabel',wraplength=700)
        self.hint.grid(row=1,column=0,sticky='w',pady=(10,12))
        urlrow=ttk.Frame(outer)
        urlrow.grid(row=2,column=0,sticky='ew')
        urlrow.columnconfigure(0,weight=1)
        self.url=tk.StringVar()
        self.entry=ttk.Entry(urlrow,textvariable=self.url,font=(family,16))
        self.entry.grid(row=0,column=0,sticky='ew',ipady=9)
        self.paste=ttk.Button(urlrow,text='Вставить ссылку',command=self._paste)
        self.paste.grid(row=0,column=1,padx=(12,0))
        self.url.trace_add('write',self._url_changed)
        self.info=ttk.Label(outer,text='',wraplength=700,font=(family,14,'bold'))
        self.info.grid(row=3,column=0,sticky='ew',pady=(18,0))
        self.quality_frame=ttk.Frame(outer)
        self.quality_frame.grid(row=4,column=0,sticky='ew',pady=(12,0))
        self.quality_frame.columnconfigure(0,weight=1)
        ttk.Label(self.quality_frame,text='Качество видео').grid(row=0,column=0,sticky='w',pady=(0,6))
        self.quality=ttk.Combobox(self.quality_frame,state='readonly',font=(family,14))
        self.quality.grid(row=1,column=0,sticky='ew')
        self.quality.bind('<<ComboboxSelected>>',lambda e:self._quality_selected())
        self.audio_label=ttk.Label(self.quality_frame,text='Звуковая дорожка')
        self.audio_label.grid(row=2,column=0,sticky='w',pady=(12,6))
        self.audio=ttk.Combobox(self.quality_frame,state='readonly',font=(family,14))
        self.audio.grid(row=3,column=0,sticky='ew')
        self.audio.bind('<<ComboboxSelected>>',lambda e:self._audio_selected())
        self.quality_frame.grid_remove()
        actions=ttk.Frame(outer)
        actions.grid(row=5,column=0,sticky='ew',pady=20)
        self.main=ttk.Button(actions,text='Скачать',style='Main.TButton',command=self._main)
        self.main.pack(side='left')
        self.stop=ttk.Button(actions,text='Отменить',command=self._cancel)
        self.open_button=ttk.Button(actions,text='Открыть папку с видео',command=self._open_folder)
        self.headline=ttk.Label(outer,text='',wraplength=700)
        self.headline.grid(row=6,column=0,sticky='ew')
        self.detail=ttk.Label(outer,text='',style='Hint.TLabel',wraplength=700)
        self.detail.grid(row=7,column=0,sticky='ew',pady=(8,8))
        self.progress=ttk.Progressbar(outer,mode='indeterminate')
        self.progress.grid(row=8,column=0,sticky='ew',pady=(0,14))
        self.progress.grid_remove()
        outer.rowconfigure(9,weight=1)
        self.footer=ttk.Label(outer,text='Видео появится на рабочем столе\nв папке «Видео с Ютуба»',style='Hint.TLabel')
        self.footer.grid(row=10,column=0,sticky='sw',pady=(12,0))
        self.outer=outer
        root.bind('<Return>',lambda event:self._main() if event.widget != self.paste and event.widget not in (self.open_button, self.login) else None)
        root.bind('<Configure>',lambda event:self._resize() if event.widget == root else None)
        self.entry.focus_set()
        self._render()

    def _resize(self):
        width=max(300,self.root.winfo_width()-60)
        for widget in (self.info,self.headline,self.detail,self.hint,self.footer): widget.configure(wraplength=width)
        self._video_title()

    def _video_title(self):
        if not self.video: return
        title=self.video.title
        width=max(300,self.root.winfo_width()-60)
        face=font.Font(font=self.info['font'])
        if face.measure(title)>width:
            while title and face.measure(title+'…')>width: title=title[:-1]
            title+='…'
        self.info.configure(text=title)

    def _fit_height(self):
        if self.root.winfo_width()<100: return
        self.root.update_idletasks()
        requested=self.root.winfo_reqheight()
        if requested>self.root.winfo_height():
            self.root.geometry(f'{self.root.winfo_width()}x{min(requested,self.available_height)}')

    def _url_changed(self,*args):
        self.state.url=self.url.get()
        if not self.state.busy and self.video:
            self.video=None
            self.result=None
            self.state.phase='idle'
            self.state.message=''
            self.state.retry=None
        self._render()

    def _quality_selected(self): self.state.quality_index=self.quality.current()

    def _audio_selected(self):
        if self.state.busy or not self.video: return
        index=self.audio.current()
        if not 0 <= index < len(self.video.audio_tracks): return
        height=self.video.qualities[self.state.quality_index].height
        self.video=select_audio_track(self.video,index)
        self.state.audio_index=index
        self.state.quality_index=next((i for i,q in enumerate(self.video.qualities) if q.height==height),self.video.recommended_index)
        self._render()

    def _paste(self):
        try:
            text=self.root.clipboard_get().strip()
            self.url.set(text)
            self.entry.focus_set()
            self.entry.icursor('end')
        except tk.TclError:
            self.state.message='Сначала скопируйте ссылку на видео в браузере.'
            self._render()

    def _work(self,operation,fn):
        if self.worker and self.worker.is_alive(): return
        self.cancel=threading.Event()
        def work():
            try:
                result=fn()
                self.events.put({'type':'complete','operation':operation,'result':result})
            except Cancelled:
                self.events.put({'type':'cancelled','operation':operation})
            except Exception as exc:
                logging.getLogger(__name__).warning('%s failed: %s',operation,type(exc).__name__)
                self.events.put({'type':'error','operation':operation,'error':exc})
        self.worker=threading.Thread(target=work,daemon=False)
        self.worker.start()
        self._render()

    def _prepare(self):
        phase='updating' if self.components else 'preparing'
        if not self.state.begin(phase): return
        self.next_check=time.monotonic()+3600
        self._work('prepare',lambda:self.manager.ensure_ready(self.events.put,self.cancel))

    def _login(self):
        if self.state.busy:
            return
        if self.use_login:
            choice = messagebox.askyesnocancel('YouTube',
                'Да — открыть Firefox для смены аккаунта или выхода.\n'
                'Нет — отключить использование аккаунта в приложении.', parent=self.root)
        else:
            choice = messagebox.askokcancel('Войти в YouTube',
                'Включите VPN для всего компьютера. В отдельном окне Firefox нажмите «Войти», '
                'затем закройте это окно. Используйте его только для YouTube.\n\n'
                'Разрешить yt-dlp использовать cookies этого профиля для ссылок YouTube до отключения? '
                'YouTube может ограничить или заблокировать аккаунт.', parent=self.root)
            if not choice:
                return
        if choice is None:
            return
        try:
            if choice:
                open_login(self.profile)
            save_state(self.login_settings, {'enabled': choice})
        except (VideoError, OSError) as error:
            messagebox.showerror('YouTube', str(error) if isinstance(error, VideoError)
                                 else 'Не удалось открыть профиль Firefox.', parent=self.root)
            return
        self.use_login = choice
        self._url_changed()
        self.state.message = ('Войдите в YouTube и закройте окно Firefox.' if choice
                              else 'Использование аккаунта отключено.')
        self._render()

    def _main(self):
        if self.state.busy or (self.worker and self.worker.is_alive()): return
        if self.state.retry == 'prepare':
            self._prepare(); return
        if not self.url.get().strip(): return
        if not self.components:
            self._prepare(); return
        options = {"profile": self.profile} if self.use_login else {}
        if self.video and (self.state.phase == 'choosing' or self.state.retry == 'download'):
            index=self.quality.current()
            if not 0 <= index < len(self.video.qualities): return
            url=self.url.get(); video=self.video; quality=video.qualities[index]
            if not self.state.begin('downloading'): return
            self._work('download',lambda:download_video(url,video,quality,self.components,
                self._destination(),self.events.put,self.cancel,**options))
        else:
            try: url=validate_url(self.url.get())
            except VideoError as exc:
                self.state.fail(str(exc),'inspect');self._render();self.entry.focus_set();return
            self.state.begin('inspecting')
            self._work('inspect',lambda:inspect_video(url,self.components,self.cancel,**options))

    def _destination(self):
        if self.destination is None: self.destination=desktop_dir()/'Видео с Ютуба'
        return self.destination

    def _cancel(self):
        self.cancel.set()
        self.stop.configure(state='disabled')
        self.headline.configure(text='Останавливаем скачивание…')

    def _poll(self):
        try:
            for _ in range(100):
                event=self.events.get_nowait()
                kind=event['type']
                if kind == 'progress': self._progress(event.get('percent'))
                elif kind == 'status': self.detail.configure(text=event['message'])
                elif kind == 'updating':
                    if self.state.phase in ('updating','preparing'):
                        self.headline.configure(text=UPDATE_TEXT if self.components else 'Подготавливаем приложение.\nПожалуйста, подождите — обычно это занимает несколько минут.')
                elif kind == 'complete':
                    if event['operation'] == 'prepare':
                        self.components=event['result'];self.state.finish_update()
                    elif event['operation'] == 'inspect':
                        self.video=event['result'];self.state.phase='choosing'
                        self.state.quality_index=self.video.recommended_index
                        self.state.audio_index=self.video.recommended_audio_index
                    else:
                        self.result=event['result'];self.state.phase='done';self.state.message='Видео скачано!'
                    self._render()
                elif kind == 'cancelled':
                    self.state.phase='choosing' if self.video else 'idle'
                    self.state.message='Скачивание отменено. Можно попробовать ещё раз.'
                    self._render()
                elif kind == 'error':
                    if event['operation'] == 'prepare' and self.manager.last_verified:
                        self.components=self.manager.last_verified
                        self.state.finish_update(friendly_error(event['error'], updating=True))
                    else:
                        retry={'prepare':'prepare','inspect':'inspect','download':'download'}[event['operation']]
                        self.state.fail(friendly_error(event['error']),retry)
                    self._render()
        except queue.Empty: pass
        if self.closing:
            if not self.worker or not self.worker.is_alive(): self.root.destroy();return
        self.root.after(50,self._poll)

    def _progress(self,percent):
        if percent is None:
            if str(self.progress['mode']) != 'indeterminate': self.progress.configure(mode='indeterminate');self.progress.start(12)
        else:
            self.progress.stop();self.progress.configure(mode='determinate',value=max(0,min(100,percent)))

    def _render(self):
        phase=self.state.phase
        disabled='disabled' if self.state.busy else 'normal'
        self.entry.configure(state=disabled);self.paste.configure(state=disabled)
        self.login.configure(state=disabled, text='Аккаунт YouTube' if self.use_login else 'Войти в YouTube')
        self.main.configure(state=disabled)
        self.stop.pack_forget();self.open_button.pack_forget()
        if self.state.busy:
            self.progress.grid();self.progress.configure(mode='indeterminate');self.progress.start(12)
        else:
            self.progress.stop();self.progress.grid_remove();self.detail.configure(text='')
        if self.video and phase in ('choosing','downloading','done','updating','error'):
            self._video_title()
            self.quality.configure(values=[q.label for q in self.video.qualities],state='disabled' if self.state.busy else 'readonly')
            self.quality.current(self.state.quality_index)
            if len(self.video.audio_tracks)>1:
                self.audio.configure(values=[t.label for t in self.video.audio_tracks],state='disabled' if self.state.busy else 'readonly')
                self.audio.current(self.state.audio_index)
                self.audio_label.grid();self.audio.grid()
            else:
                self.audio_label.grid_remove();self.audio.grid_remove()
            self.quality_frame.grid()
        else:
            self.info.configure(text='');self.quality_frame.grid_remove()
        if phase == 'preparing': headline='Подготавливаем приложение.\nПожалуйста, подождите — обычно это занимает несколько минут.'
        elif phase == 'updating': headline=UPDATE_TEXT
        elif phase == 'inspecting': headline='Находим видео и доступное качество…'
        elif phase == 'choosing': headline='Язык и качество уже выбраны. Нажмите «Скачать видео».'
        elif phase == 'downloading':
            headline='Скачиваем видео. Пожалуйста, подождите.'
            self.stop.configure(state='normal');self.stop.pack(side='left',padx=(12,0))
        else: headline=self.state.message
        if self.state.message and not self.state.busy and self.state.message != headline:
            headline=self.state.message + '\n' + headline
        self.headline.configure(text=headline)
        text='Скачать видео' if phase in ('choosing','downloading') else 'Повторить' if phase == 'error' else 'Выбрать качество и язык'
        self.main.configure(text=text)
        self.main.pack_forget()
        if self.url.get().strip() or self.state.retry == 'prepare': self.main.pack(side='left',before=self.stop if self.stop.winfo_manager() else self.open_button if self.open_button.winfo_manager() else None)
        if self.result or (phase == 'error' and self.state.retry == 'download'):
            self.open_button.pack(side='left',padx=(12,0))
        if self.video: self._fit_height()

    def _daily_check(self):
        if not self.closing and not self.state.busy and time.monotonic() >= self.next_check and self.manager.due():
            self._prepare()
        if not self.closing: self.root.after(60000,self._daily_check)

    def _open_folder(self):
        try:
            folder=self._destination();folder.mkdir(parents=True,exist_ok=True)
            if sys.platform == 'win32': os.startfile(folder)
            elif sys.platform == 'darwin': subprocess.Popen(['open',str(folder)])
            else: subprocess.Popen(['xdg-open',str(folder)])
        except OSError as exc:
            self.state.message=friendly_error(exc);self._render()

    def close(self):
        self.closing=True;self.cancel.set()
        if self.worker and self.worker.is_alive():
            self.state.phase='preparing';self._render()
            self.headline.configure(text='Завершаем работу. Пожалуйста, подождите…')
        else: self.root.destroy()
