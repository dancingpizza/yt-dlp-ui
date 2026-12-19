from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from video_downloader.login import open_login, session_args
from video_downloader.errors import VideoError


class LoginTests(TestCase):
    def test_only_opted_in_youtube_urls(self):
        url = 'https://youtu.be/test'
        self.assertEqual(session_args(url, None), [])
        with TemporaryDirectory() as folder:
            profile = Path(folder) / 'youtube-firefox'
            with patch('video_downloader.login.firefox', return_value='Firefox'), patch('subprocess.Popen') as launch:
                open_login(profile)
                self.assertIn(str(profile.resolve()), launch.call_args.args[0])
            with self.assertRaises(VideoError):
                session_args(url, profile)
            (profile / 'cookies.sqlite').touch()
            self.assertEqual(session_args(url, profile), ['--cookies-from-browser', 'firefox:' + str(profile.resolve())])
            for other in ['https://youtube.com.example.org', 'http://youtube.com', 'https://example.com']:
                self.assertEqual(session_args(other, profile), [])
