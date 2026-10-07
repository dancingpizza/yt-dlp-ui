import sys
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from video_downloader.components import ComponentManager, ComponentError, component_lock
from video_downloader.state import load_state,save_state
from video_downloader.downloads import publish_completed

class ReviewRegressionTests(unittest.TestCase):
    def test_complete_file_is_published_without_copy_window(self):
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'source.mp4'; target=Path(folder)/'final.mp4'
            source.write_bytes(b'complete-video')
            publish_completed(source,target,Event())
            self.assertEqual(target.read_bytes(),b'complete-video')
            source.write_bytes(b'replacement')
            with self.assertRaises(FileExistsError): publish_completed(source,target,Event())
            self.assertEqual(target.read_bytes(),b'complete-video')

    def test_verified_previous_version_recovers_offline(self):
        with tempfile.TemporaryDirectory() as folder:
            manager=ComponentManager(Path(folder))
            def records(version):
                entries={}
                for key,names in [('ytdlp',['yt-dlp.exe']),('ffmpeg',['ffmpeg.exe','ffprobe.exe']),('deno',['deno.exe'])]:
                    directory=Path(folder)/'components'/key/version;directory.mkdir(parents=True)
                    for name in names: (directory/name).write_bytes(version.encode())
                    entries[key]={'directory':str(directory.relative_to(folder)),'version':version}
                return entries
            save_state(manager.state_path,{'components':records('bad'),'previous_components':records('good'),'last_check':0})
            manager.last_verified=manager.current()
            def verify(path):
                if path.read_bytes()==b'bad': raise ComponentError('broken')
            with patch('video_downloader.components.verify_executable',side_effect=verify),patch('video_downloader.components.get_release',side_effect=OSError('offline')):
                ready=manager.ensure_ready(lambda e:None,Event())
            self.assertEqual(ready.ytdlp.read_bytes(),b'good')
            self.assertEqual(manager.last_verified,ready)
            self.assertEqual(load_state(manager.state_path)['components']['ytdlp']['version'],'good')

    def test_prune_keeps_only_active_and_previous(self):
        with tempfile.TemporaryDirectory() as folder:
            manager=ComponentManager(Path(folder))
            for version in ('active','previous','obsolete','abandoned'):
                p=Path(folder)/'components'/'ytdlp'/version;p.mkdir(parents=True);(p/'yt-dlp.exe').write_bytes(b'x')
            save_state(manager.state_path,{'components':{'ytdlp':{'directory':'components/ytdlp/active'}},'previous_components':{'ytdlp':{'directory':'components/ytdlp/previous'}}})
            abandoned=Path(folder)/'prepare-interrupted';abandoned.mkdir();(abandoned/'large.zip').write_bytes(b'orphan')
            manager.prune_versions()
            self.assertFalse(abandoned.exists())
            versions=sorted(p.name for p in (Path(folder)/'components'/'ytdlp').iterdir())
            self.assertEqual(versions,['active','previous'])

    def test_failed_verification_clears_stale_fallback(self):
        with tempfile.TemporaryDirectory() as folder:
            manager=ComponentManager(Path(folder));manager.last_verified=object()
            with patch.object(manager,'current',return_value=None),patch('video_downloader.components.get_release',side_effect=OSError('offline')):
                with self.assertRaises(OSError): manager.ensure_ready(lambda e:None,Event())
            self.assertIsNone(manager.last_verified)

    def test_unchanged_check_keeps_previous_and_repaired_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            manager=ComponentManager(Path(folder))
            active={};previous={}
            tools=[('ytdlp','yt-dlp/yt-dlp','yt-dlp.exe',['yt-dlp.exe']),('ffmpeg','yt-dlp/FFmpeg-Builds','ffmpeg-master-latest-win64-gpl.zip',['ffmpeg.exe','ffprobe.exe']),('deno','denoland/deno','deno-x86_64-pc-windows-msvc.zip',['deno.exe'])]
            releases={}
            for key,repo,asset,names in tools:
                for version,dictionary in [('v1-1-repaired',active),('v0-0',previous)]:
                    directory=Path(folder)/'components'/key/version;directory.mkdir(parents=True)
                    for name in names: (directory/name).write_bytes(b'healthy')
                    dictionary[key]={'version':'v1-1' if dictionary is active else 'v0-0','directory':str(directory.relative_to(folder))}
                releases[repo]={'tag_name':'v1','assets':[{'name':asset,'id':1,'browser_download_url':'https://example/'+asset}]}
            save_state(manager.state_path,{'components':active,'previous_components':previous,'last_check':0})
            with patch('video_downloader.components.get_release',side_effect=lambda repo:releases[repo]),patch('video_downloader.components.download_file',side_effect=AssertionError('unchanged tools must not redownload')):
                manager.check_updates(lambda e:None,Event())
            self.assertEqual(load_state(manager.state_path)['previous_components'],previous)
            self.assertTrue((Path(folder)/'components/ytdlp/v0-0/yt-dlp.exe').exists())

if __name__=='__main__': unittest.main()
