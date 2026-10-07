import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from video_downloader.downloads import video_from_metadata, validate_url, download_video, VideoError
from video_downloader.components import ComponentPaths, Cancelled
from video_downloader.processes import run_process


def metadata(heights=(360,720,1080,2160)):
    return {'id': 'abc', 'title': 'Мамин рецепт', 'formats': [
        {'format_id': str(h), 'height': h, 'vcodec': 'avc1.64002a', 'acodec': 'none', 'ext': 'mp4', 'tbr': h}
        for h in heights] + [{'format_id': '140', 'vcodec': 'none', 'acodec': 'mp4a.40.2', 'ext': 'm4a', 'abr':128}]}

class DownloadTests(unittest.TestCase):
    def test_quality_recommendation(self):
        for heights, expected in [((360,720,1080,2160),1080),((360,720),720),((1440,2160),1440)]:
            video = video_from_metadata(metadata(heights))
            self.assertEqual(video.qualities[video.recommended_index].height, expected)
            self.assertTrue(all(q.compatible for q in video.qualities))
            self.assertTrue(all(q.selector.endswith('+140') for q in video.qualities))

    def test_original_format_is_labelled_and_missing_sound_rejected(self):
        data = metadata((1080,))
        data['formats'][0]['vcodec'] = 'vp9'
        quality = video_from_metadata(data).qualities[0]
        self.assertFalse(quality.compatible)
        self.assertIn('исходный формат', quality.label)
        data['formats'].pop()
        with self.assertRaises(VideoError): video_from_metadata(data)

    def test_playlist_and_live_are_rejected(self):
        with self.assertRaises(VideoError): video_from_metadata({'_type':'playlist','entries':[]})
        data = metadata(); data['is_live'] = True
        with self.assertRaises(VideoError): video_from_metadata(data)
        self.assertEqual(validate_url(' https://www.youtube.com/watch?v=a&list=b '), 'https://www.youtube.com/watch?v=a&list=b')
        for bad in ['', 'file:///tmp/a', '--exec command', 'https://', 'https://user:password@example.com/a']:
            with self.assertRaises(VideoError): validate_url(bad)

    def test_process_output_and_errors(self):
        self.assertEqual(run_process([sys.executable,'-X','utf8','-c','print("Привет")'], threading.Event()).strip(),'Привет')
        with self.assertRaises(VideoError) as caught:
            run_process([sys.executable,'-c','import sys; print("private", file=sys.stderr); sys.exit(2)'], threading.Event())
        self.assertIn('private', caught.exception.details)

    def test_cancel_stops_children(self):
        with tempfile.TemporaryDirectory() as folder:
            marker = Path(folder)/'child-survived'
            child = 'import time; from pathlib import Path; time.sleep(1.5); Path(' + repr(str(marker)) + ').write_text("alive")'
            parent = 'import subprocess,sys,time; subprocess.Popen([sys.executable,"-c",'+repr(child)+']); print("started",flush=True); time.sleep(30)'
            cancel = threading.Event()
            def on_line(line):
                if line == 'started': cancel.set()
            with self.assertRaises(Cancelled): run_process([sys.executable,'-c',parent],cancel,on_line=on_line)
            time.sleep(1.7)
            self.assertFalse(marker.exists())

    def test_download_publish_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder)
            video = video_from_metadata(metadata((720,)))
            tools = ComponentPaths(Path('/tools/yt-dlp.exe'),Path('/tools/ffmpeg.exe'),Path('/tools/ffprobe.exe'),Path('/tools/deno.exe'))
            commands=[]
            def process(args, cancel, on_line=None, **kwargs):
                commands.append(args)
                template = args[args.index('-o')+1]
                target = Path(template.replace('%(ext)s', 'mp4'))
                target.write_bytes(b'video-with-sound')
                on_line('VYFILE:' + json.dumps(str(target)))
                return ''
            with patch('video_downloader.downloads.run_process', side_effect=process):
                result=download_video('https://example.com/video',video,video.qualities[0],tools,destination,lambda e:None,threading.Event())
                self.assertEqual(result.name,'Мамин рецепт [abc].mp4')
                self.assertEqual(result.read_bytes(),b'video-with-sound')
                with self.assertRaises(VideoError): download_video('https://example.com/video',video,video.qualities[0],tools,destination,lambda e:None,threading.Event())
            self.assertIn('--ignore-config', commands[0])
            self.assertIn('--no-playlist', commands[0])
            self.assertFalse(any(p.name.startswith('.download-') for p in destination.iterdir()))

if __name__ == '__main__': unittest.main()
