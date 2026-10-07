import hashlib
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from threading import Event
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from video_downloader.components import ComponentManager, component_lock, update_due, safe_extract, ComponentError
from video_downloader.state import load_state

class ComponentTests(unittest.TestCase):
    def test_daily_boundary(self):
        self.assertFalse(update_due(0, 86399))
        self.assertTrue(update_due(0, 86400))
        self.assertTrue(update_due(None, 0))
        self.assertTrue(update_due('corrupt', 1))
        self.assertTrue(update_due(9999, 0))

    def test_archive_cannot_escape(self):
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / 'bad.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('../escape.exe', b'bad')
            with self.assertRaises(ComponentError): safe_extract(archive, Path(folder) / 'target', Event())
            self.assertFalse((Path(folder) / 'escape.exe').exists())

    def test_concurrent_update_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with component_lock(root):
                with self.assertRaises(ComponentError):
                    with component_lock(root): pass
            with component_lock(root): pass

    def test_first_install_and_failed_update_preserve_working_version(self):
        with tempfile.TemporaryDirectory() as folder:
            manager = ComponentManager(Path(folder))
            release_number = [1]
            def release(repo):
                if 'FFmpeg' in repo:
                    name = 'ffmpeg-master-latest-win64-gpl.zip'
                elif repo == 'denoland/deno': name = 'deno-x86_64-pc-windows-msvc.zip'
                else: name = 'yt-dlp.exe'
                return {'tag_name': f'v{release_number[0]}', 'assets': [{'name': name, 'id': release_number[0], 'browser_download_url': 'https://example/' + name}]}
            def download(url, target, emit, cancel):
                if url.endswith('yt-dlp.exe'): target.write_bytes(b'old' if release_number[0] == 1 else b'new')
                else:
                    with zipfile.ZipFile(target, 'w') as z:
                        names = ['deno.exe'] if 'deno-' in url else ['bin/ffmpeg.exe', 'bin/ffprobe.exe', 'LICENSE.txt']
                        for name in names: z.writestr(name, b'binary')
            with patch('video_downloader.components.get_release', side_effect=release), patch('video_downloader.components.download_file', side_effect=download), patch('video_downloader.components.verify_executable'):
                paths = manager.ensure_ready(lambda e: None, Event())
                self.assertEqual(paths.ytdlp.read_bytes(), b'old')
                release_number[0] = 2
                with patch('video_downloader.components.verify_executable', side_effect=ComponentError('broken')):
                    with self.assertRaises(ComponentError): manager.check_updates(lambda e: None, Event())
                self.assertEqual(manager.current().ytdlp.read_bytes(), b'old')
                self.assertEqual(load_state(manager.state_path)['components']['ytdlp']['version'], 'v1-1')

    def test_checksum_failure_does_not_install(self):
        with tempfile.TemporaryDirectory() as folder:
            manager = ComponentManager(Path(folder))
            release = {'tag_name': 'v1', 'assets': [{'name': 'yt-dlp.exe', 'id': 1, 'browser_download_url': 'https://example/bin', 'digest': 'sha256:' + '0'*64}]}
            with patch('video_downloader.components.get_release', return_value=release), patch('video_downloader.components.download_file', side_effect=lambda url, p, emit, cancel: p.write_bytes(b'bad')):
                with self.assertRaises(ComponentError): manager.ensure_ready(lambda e: None, Event())
                self.assertIsNone(manager.current())

    def test_offline_first_run_can_retry(self):
        with tempfile.TemporaryDirectory() as folder:
            manager = ComponentManager(Path(folder))
            with patch('video_downloader.components.get_release', side_effect=OSError('offline')):
                with self.assertRaises(OSError): manager.ensure_ready(lambda e: None, Event())
            self.assertIsNone(manager.current())
            with component_lock(Path(folder)): pass

if __name__ == '__main__': unittest.main()
