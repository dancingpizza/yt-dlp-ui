import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from video_downloader.ui_state import ViewState

class UIStateTests(unittest.TestCase):
    def test_update_blocks_download_preserves_selection(self):
        state=ViewState(phase='choosing',url='https://example.com/a',quality_index=2)
        self.assertTrue(state.can_download)
        state.begin('updating')
        self.assertFalse(state.can_download)
        self.assertFalse(state.begin('inspecting'))
        state.finish_update()
        self.assertEqual(state.phase,'choosing')
        self.assertEqual(state.url,'https://example.com/a')
        self.assertEqual(state.quality_index,2)

    def test_first_run_failure_can_retry(self):
        state=ViewState()
        state.begin('preparing')
        state.fail('Нет интернета',retry='prepare')
        self.assertEqual(state.retry,'prepare')
        self.assertFalse(state.can_download)
        self.assertTrue(state.begin('preparing'))
        state.finish_update()
        self.assertEqual(state.phase,'idle')
        self.assertTrue(state.can_download)

    def test_existing_version_after_update_error(self):
        state=ViewState(phase='idle')
        state.begin('updating')
        state.finish_update('Не удалось обновить. Можно продолжить с текущей версией.')
        self.assertTrue(state.can_download)
        self.assertIn('продолжить',state.message)

    def test_duplicate_click_does_not_start_second_task(self):
        state=ViewState(phase='idle')
        self.assertTrue(state.begin('inspecting'))
        self.assertFalse(state.begin('inspecting'))
        self.assertFalse(state.can_download)

if __name__ == '__main__': unittest.main()
