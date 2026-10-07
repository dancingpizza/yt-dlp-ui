"""Real yt-dlp/FFmpeg protocol using our own generated, local test video."""
import functools
import http.server
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from video_downloader.components import ComponentPaths
from video_downloader.errors import VideoError
from video_downloader.downloads import VideoInfo,Quality,download_video,inspect_video

@unittest.skipUnless(os.environ.get('VY_REAL_TOOLS'),'Set VY_REAL_TOOLS and VY_YTDLP/VY_FFMPEG to run actual tool integration')
class RealToolsTests(unittest.TestCase):
    def test_real_download_preserves_playable_video_and_audio(self):
        from mutagen.mp4 import MP4
        ytdlp=Path(os.environ['VY_YTDLP']).resolve()
        ffmpeg=Path(os.environ['VY_FFMPEG']).resolve()
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=root/'fixture.mp4'
            subprocess.run([str(ffmpeg),'-hide_banner','-loglevel','error','-f','lavfi','-i','testsrc=size=160x90:rate=10','-f','lavfi','-i','sine=frequency=440:sample_rate=44100','-t','1','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-shortest','-y',str(source)],check=True,timeout=30)
            class Handler(http.server.SimpleHTTPRequestHandler):
                def log_message(self,*args): pass
            server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(root)))
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                tools=ComponentPaths(ytdlp,ffmpeg,ffmpeg.with_name('ffprobe'),root/'unused-deno')
                quality=Quality(90,'Test','best',True)
                video=VideoInfo('fixture','Наш тест со звуком',[quality],0)
                events=[]
                result=download_video(f'http://127.0.0.1:{server.server_port}/fixture.mp4',video,quality,tools,root/'Видео с Ютуба',events.append,threading.Event())
                self.assertEqual(result.read_bytes(),source.read_bytes())
                self.assertGreater(MP4(result).info.length,.5)
                self.assertEqual(MP4(result).info.channels,1)
                # Decode both streams; this catches corrupt video, not only file existence.
                subprocess.run([str(ffmpeg),'-hide_banner','-loglevel','error','-i',str(result),'-map','0:v:0','-map','0:a:0','-f','null','-'],check=True,timeout=30)
                self.assertTrue(any(e['type']=='progress' for e in events))
            finally:
                server.shutdown();server.server_close();thread.join(timeout=3)

    def test_real_metadata_and_separate_stream_merge(self):
        from mutagen.mp4 import MP4
        ytdlp=Path(os.environ['VY_YTDLP']).resolve()
        ffmpeg=Path(os.environ['VY_FFMPEG']).resolve()
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            subprocess.run([str(ffmpeg),'-hide_banner','-loglevel','error','-f','lavfi','-i','testsrc=size=160x90:rate=10','-f','lavfi','-i','sine=frequency=440:sample_rate=44100','-t','1','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-f','dash',str(root/'clip.mpd')],check=True,timeout=30)
            class Handler(http.server.SimpleHTTPRequestHandler):
                def log_message(self,*args): pass
            server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(root)))
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                tools=ComponentPaths(ytdlp,ffmpeg,ffmpeg.with_name('ffprobe'),root/'unused-deno')
                url=f'http://127.0.0.1:{server.server_port}/clip.mpd'
                video=inspect_video(url,tools,threading.Event())
                quality=video.qualities[video.recommended_index]
                self.assertEqual(quality.height,90)
                self.assertTrue(quality.compatible)
                self.assertIn('+',quality.selector)
                try:
                    result=download_video(url,video,quality,tools,root/'Видео с Ютуба',lambda e:None,threading.Event())
                except VideoError as exc:
                    self.fail(f'{exc}: {exc.details}')
                self.assertEqual(result.suffix,'.mp4')
                self.assertGreater(MP4(result).info.length,.5)
                subprocess.run([str(ffmpeg),'-hide_banner','-loglevel','error','-i',str(result),'-map','0:v:0','-map','0:a:0','-f','null','-'],check=True,timeout=30)
            finally:
                server.shutdown();server.server_close();thread.join(timeout=3)

if __name__=='__main__': unittest.main()
