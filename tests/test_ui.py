"""Exercise the real Tk window; skip when the development Python lacks Tk."""
import sys
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
try:
    import tkinter as tk
    from video_downloader.ui import App
except ImportError:
    if os.environ.get('VY_REQUIRE_TK'): raise
    tk = None
from video_downloader.components import ComponentManager, ComponentPaths, ComponentError
from video_downloader.downloads import video_from_metadata

@unittest.skipIf(tk is None,'Tk not available in this Python; run with bundled Python or on Windows')
class WindowTests(unittest.TestCase):
    def setUp(self):
        try: self.root=tk.Tk()
        except tk.TclError as exc:
            if os.environ.get('VY_REQUIRE_TK'): raise
            self.skipTest(str(exc).splitlines()[0])
        if self._testMethodName.startswith('test_large_text_layout'):
            self.root.tk.call('tk','scaling',2.67)
        self.folder=tempfile.TemporaryDirectory()
        self.manager=ComponentManager(Path(self.folder.name))
        self.paths=ComponentPaths(*(Path(self.folder.name)/name for name in ('yt-dlp.exe','ffmpeg.exe','ffprobe.exe','deno.exe')))
        self.prepare=patch.object(self.manager,'ensure_ready',return_value=self.paths)
        self.prepare.start()
        self.app=App(self.root,self.manager)
        self.pump(lambda:self.app.components is not None)

    def tearDown(self):
        if hasattr(self,'app'): self.app.close()
        self.prepare.stop()
        self.folder.cleanup()

    def pump(self,ready,timeout=3):
        deadline=time.monotonic()+timeout
        while time.monotonic()<deadline:
            self.root.update()
            if ready(): return
            time.sleep(.01)
        self.fail('UI did not reach expected state')

    def test_main_button_hidden_until_link_and_explains_next_step(self):
        self.root.update()
        self.assertFalse(self.app.main.winfo_ismapped())
        self.app.url.set('https://example.com/video');self.root.update()
        self.assertTrue(self.app.main.winfo_ismapped())
        self.assertEqual(self.app.main['text'],'Выбрать качество и язык')
        self.app.url.set('   ');self.root.update()
        self.assertFalse(self.app.main.winfo_ismapped())

    def test_paste_inspect_choose_and_update_preserve_url(self):
        with patch.object(self.root, 'clipboard_get', return_value='https://example.com/a'):
            self.app.paste.invoke()
        self.assertEqual(self.app.url.get(),'https://example.com/a')
        video=video_from_metadata({'id':'a','title':'Рецепт','formats':[{'format_id':'22','height':720,'vcodec':'avc1','acodec':'mp4a','ext':'mp4'}]})
        with patch('video_downloader.ui.inspect_video',return_value=video):
            self.app.main.invoke()
            self.pump(lambda:self.app.state.phase=='choosing')
        self.assertEqual(self.app.main['text'],'Скачать видео')
        self.assertIn('рекомендуется',self.app.quality.get())
        self.app._prepare()
        self.pump(lambda:self.app.state.phase=='choosing')
        self.assertEqual(self.app.url.get(),'https://example.com/a')
        self.assertEqual(self.app.quality.current(),0)

    def test_audio_choice_changes_download_and_survives_update(self):
        from test_audio import multilingual
        self.app.url.set('https://example.com/a')
        video=video_from_metadata(multilingual())
        with patch('video_downloader.ui.inspect_video',return_value=video):
            self.app.main.invoke()
            self.pump(lambda:self.app.state.phase=='choosing')
        self.assertIn('оригинал',self.app.audio.get())
        self.assertTrue(self.app.audio.winfo_ismapped())
        english=next(i for i,t in enumerate(video.audio_tracks) if t.language=='en')
        self.app.audio.current(english);self.app._audio_selected()
        self.app._prepare();self.pump(lambda:self.app.state.phase=='choosing')
        self.assertEqual(self.app.audio.current(),english)
        with patch('video_downloader.ui.download_video',return_value=Path(self.folder.name)/'video.mp4') as download:
            self.app.main.invoke();self.pump(lambda:self.app.state.phase=='done')
        self.assertEqual(download.call_args.args[2].selector,'137+en-audio')

    def test_retry_download_preserves_selected_audio(self):
        from test_audio import multilingual
        self.app.video=video_from_metadata(multilingual())
        self.app.url.set('https://example.com/a')
        self.app.video=video_from_metadata(multilingual())
        self.app.state.phase='choosing';self.app._render()
        english=next(i for i,t in enumerate(self.app.video.audio_tracks) if t.language=='en')
        self.app.audio.current(english);self.app._audio_selected()
        self.app.state.fail('Ошибка сети','download');self.app._render()
        with patch('video_downloader.ui.download_video',return_value=Path(self.folder.name)/'video.mp4') as download:
            self.app.main.invoke();self.pump(lambda:self.app.state.phase=='done')
        self.assertEqual(download.call_args.args[2].selector,'137+en-audio')

    def test_single_audio_control_is_hidden(self):
        self.app.video=video_from_metadata({'formats':[{'format_id':'22','height':720,'vcodec':'avc1','acodec':'mp4a'}]})
        self.app.state.phase='choosing';self.app._render();self.root.update()
        self.assertFalse(self.app.audio.winfo_ismapped())

    def test_retry_preparation_without_link(self):
        self.app.state.fail('Ошибка', 'prepare')
        self.app._render()
        self.root.update()
        self.assertTrue(self.app.main.winfo_ismapped())
        with patch.object(self.app, '_prepare') as prepare:
            self.app.main.invoke()
            prepare.assert_called_once()

    def test_update_failure_allows_verified_version(self):
        self.manager.last_verified=self.paths
        with patch.object(self.manager,'ensure_ready',side_effect=ComponentError('offline')), self.assertLogs('video_downloader.ui', level='WARNING'):
            self.app._prepare()
            self.pump(lambda:not self.app.state.busy)
        self.assertEqual(self.app.components,self.paths)
        self.assertEqual(str(self.app.main['state']),'normal')
        self.assertIn('продолжить',self.app.headline['text'])

    def test_large_text_layout_keeps_actions_inside_window(self):
        from tkinter import font
        for name in ('TkDefaultFont','TkTextFont','TkMenuFont','TkHeadingFont'):
            font.nametofont(name).configure(size=14)
        self.app.url.set('https://example.com/video')
        self.app.video=video_from_metadata({'id':'a','title':'Очень длинное название видео с описанием рецепта ' * 8,'formats':[{'format_id':'22','height':1080,'vcodec':'avc1','acodec':'mp4a','ext':'mp4'}]})
        for phase in ('choosing','downloading','done'):
            self.app.state.phase=phase;self.app._render();self.root.update()
            for widget in (self.app.paste,self.app.main,self.app.headline,self.app.footer):
                self.assertLessEqual(widget.winfo_rootx()+widget.winfo_width(), self.root.winfo_rootx()+self.root.winfo_width())
                self.assertLessEqual(widget.winfo_rooty()+widget.winfo_height(), self.root.winfo_rooty()+self.root.winfo_height())

    def test_large_text_layout_with_audio_keeps_actions_visible(self):
        from test_audio import multilingual
        self.app.url.set('https://example.com/video')
        data=multilingual();data['title']='Очень длинное название видео ' * 8
        self.app.video=video_from_metadata(data)
        self.app.state.audio_index=self.app.video.recommended_audio_index
        self.app.state.phase='choosing';self.app._render();self.root.update()
        for widget in (self.app.audio,self.app.main,self.app.headline,self.app.footer):
            self.assertLessEqual(widget.winfo_rooty()+widget.winfo_height(),self.root.winfo_rooty()+self.root.winfo_height())

    def test_destination_is_russian_desktop_folder(self):
        with patch('video_downloader.ui.desktop_dir', return_value=Path(self.folder.name)/'OneDrive'/'Рабочий стол'):
            self.assertEqual(self.app._destination(), Path(self.folder.name)/'OneDrive'/'Рабочий стол'/'Видео с Ютуба')

    def test_update_warning_is_visible_after_quality_selection(self):
        self.app.video=video_from_metadata({'id':'a','title':'Рецепт','formats':[{'format_id':'22','height':720,'vcodec':'avc1','acodec':'mp4a','ext':'mp4'}]})
        self.app.state.phase='choosing';self.app.state.begin('updating')
        self.app.state.finish_update('Не удалось обновить. Можно продолжить с текущей версией.')
        self.app._render()
        self.assertIn('Не удалось обновить',self.app.headline['text'])
        self.assertEqual(self.app.main['text'],'Скачать видео')

    def test_disk_full_error_explains_recovery(self):
        from video_downloader.ui import friendly_error
        from video_downloader.errors import VideoError
        self.assertIn('Освободите',friendly_error(VideoError('failed','ERROR: No space left on device')))

    def test_empty_clipboard_produces_instruction(self):
        with patch.object(self.root, 'clipboard_get', side_effect=tk.TclError('empty')):
            self.app.paste.invoke()
        self.assertIn('скопируйте',self.app.headline['text'])

if __name__ == '__main__': unittest.main()
