import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from video_downloader.paths import safe_filename, desktop_dir, app_dir
from video_downloader.state import load_state, save_state

class PathTests(unittest.TestCase):
    def test_windows_names_and_unicode(self):
        self.assertEqual(safe_filename('CON', 'abc'), 'CON [abc]')
        self.assertEqual(safe_filename('Мама: рецепт / пирога?', 'xyz'), 'Мама_ рецепт _ пирога_ [xyz]')
        self.assertNotIn('/', safe_filename('a', '../b'))
        self.assertLessEqual(len(safe_filename('а' * 400, 'abc')), 150)

    def test_redirected_desktop(self):
        with patch('video_downloader.paths.sys.platform', 'win32'), patch('video_downloader.paths._windows_desktop', return_value=Path('C:/Users/Мама/OneDrive/Desktop')):
            self.assertEqual(desktop_dir(), Path('C:/Users/Мама/OneDrive/Desktop'))

    def test_private_app_dir(self):
        with patch.dict('os.environ', {'LOCALAPPDATA': '/tmp/мама'}):
            self.assertEqual(app_dir(), Path('/tmp/мама')/'VideosYouTube')

    def test_state_roundtrip_and_corruption(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'state.json'
            self.assertEqual(load_state(path), {})
            save_state(path, {'last_check': 123, 'title': 'Мама'})
            self.assertEqual(load_state(path), {'last_check': 123, 'title': 'Мама'})
            path.write_text('{broken')
            self.assertEqual(load_state(path), {})
            path.write_text('[]')
            self.assertEqual(load_state(path), {})

if __name__ == '__main__': unittest.main()
