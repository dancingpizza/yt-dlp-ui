import unittest
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

from video_downloader.components import ComponentError, get_release, release_assets
from video_downloader.errors import VideoError
from video_downloader.messages import friendly_error


class ReleaseTests(unittest.TestCase):
    def test_limited_api(self):
        for code in (403, 429):
            latest, listing = MagicMock(), MagicMock()
            latest.__enter__.return_value.geturl.return_value = 'https://github.com/a/b/releases/tag/v1'
            listing.__enter__.return_value.read.return_value = (
                b'<li><a href="/a/b/releases/download/v1/tool.exe">tool</a>sha256:' + b'a'*64 + b'</li>')
            with patch('video_downloader.components.request', side_effect=[
                    HTTPError('url', code, 'limited', {}, None), latest, listing]) as request:
                asset, = get_release('a/b')['assets']
                request.assert_called_with('https://github.com/a/b/releases/expanded_assets/v1')
                self.assertEqual(asset['digest'], 'sha256:' + 'a'*64)
                self.assertEqual(asset['browser_download_url'], 'https://github.com/a/b/releases/download/v1/tool.exe')

    def test_no_cross_row_or_wrong_publisher_digest(self):
        with self.assertRaises(ComponentError):
            release_assets('a/b', 'v1', '<li href="/a/b/releases/download/v1/tool"></li>'
                           '<li href="/other/b/releases/download/v1/tool">sha256:' + 'a'*64 + '</li>')

    def test_errors(self):
        error = HTTPError('url', 403, 'limited', {}, None)
        self.addCleanup(error.close)
        self.assertIn('GitHub', friendly_error(error))
        self.assertIn('Можно скачивать', friendly_error(error, updating=True))
        self.assertIn('YouTube', friendly_error(VideoError('error', 'HTTP Error 403')))
        self.assertIn('робот', friendly_error(VideoError('error', 'Sign in to confirm you’re not a bot')))
