import sys
import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from threading import Event
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from video_downloader.components import ComponentManager, ComponentError, macos_tools, verify_executable


class MacComponentsTests(unittest.TestCase):
    def test_architecture_selects_native_assets(self):
        self.assertEqual(macos_tools('arm64')['deno'][1], 'deno-aarch64-apple-darwin.zip')
        self.assertEqual(macos_tools('x86_64')['ffmpeg'][1], 'ffmpeg-darwin-x64')
        with self.assertRaises(ComponentError): macos_tools('unsupported')

    def test_mac_install_renames_tools_and_keeps_them_executable(self):
        tools = macos_tools('arm64')
        def release(repo):
            names = [asset for source, asset, _ in tools.values() if source == repo]
            if repo == 'eugeneware/ffmpeg-static': names.append('ffprobe-darwin-arm64')
            return {'tag_name': 'v1', 'assets': [
                {'name': asset, 'id': i, 'browser_download_url': 'https://example/' + asset,
                 'digest': 'sha256:' + hashlib.sha256(b'tool').hexdigest()}
                for i, asset in enumerate(names)]}
        def download(url, target, emit, cancel):
            if url.endswith('.zip'):
                with zipfile.ZipFile(target, 'w') as archive: archive.writestr('deno', b'tool')
            else: target.write_bytes(b'tool')
        with tempfile.TemporaryDirectory() as folder:
            manager = ComponentManager(Path(folder), tools)
            with patch('video_downloader.components.get_release', side_effect=release), \
                 patch('video_downloader.components.download_file', side_effect=download), \
                 patch('video_downloader.components.verify_executable'):
                # ZIP bytes differ from the synthetic raw binary checksum.
                with patch('video_downloader.components._checksum',
                           side_effect=lambda asset, *args: None if asset['name'].endswith('.zip') else hashlib.sha256(b'tool').hexdigest()):
                    paths = manager.ensure_ready(lambda event: None, Event())
                self.assertEqual([p.name for p in (paths.ytdlp, paths.ffmpeg, paths.ffprobe, paths.deno)],
                                 ['yt-dlp', 'ffmpeg', 'ffprobe', 'deno'])
                if sys.platform != 'win32':
                    for path in (paths.ytdlp, paths.ffmpeg, paths.ffprobe, paths.deno):
                        self.assertTrue(path.stat().st_mode & 0o111)
                self.assertEqual(manager.current(), paths)
                self.assertEqual(paths.ffmpeg.parent, paths.ffprobe.parent)
                self.assertEqual(manager.ensure_ready(lambda event: None, Event()), paths)

    def test_ffmpeg_uses_single_dash_version(self):
        with patch('video_downloader.components.subprocess.run') as run:
            run.return_value.returncode = 0
            verify_executable(Path('/tools/ffmpeg'))
            self.assertEqual(run.call_args.args[0], [str(Path('/tools/ffmpeg')), '-version'])

    def test_mac_first_launch_allows_more_than_twenty_seconds(self):
        with patch('video_downloader.components.sys.platform', 'darwin'), \
             patch('video_downloader.components.subprocess.run') as run:
            run.return_value.returncode = 0
            verify_executable(Path('/tools/yt-dlp'))
            self.assertGreaterEqual(run.call_args.kwargs['timeout'], 60)


if __name__ == '__main__': unittest.main()
