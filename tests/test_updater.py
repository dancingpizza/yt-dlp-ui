from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import tempfile
from threading import Event
import unittest
from unittest.mock import patch

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from video_downloader import updater


class UpdatesTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.key = Ed25519PrivateKey.generate()
        self.enterContext(patch.object(updater, 'PUBLIC_KEY', self.key.public_key().public_bytes_raw()))
        self.enterContext(patch.object(updater, 'VERSION', '0.2.9'))

    def manifest(self, version='0.2.10'):
        digest = sha256(b'installer').hexdigest()
        signature = self.key.sign(f'VideosYouTube-Windows-x64/{version}/{digest}'.encode())
        return dict(version=version, sha256=digest, signature=signature.hex())

    def test_old_or_current_is_ignored(self):
        for version in ('0.2.8', '0.2.9'):
            self.assertIsNone(updater.verify(self.manifest(version)))

    def test_tampered_metadata(self):
        with self.assertRaises(InvalidSignature):
            updater.verify(dict(self.manifest(), version='0.3.0'))

    def test_download_and_recheck_before_launch(self):
        data = self.manifest()
        with patch.object(updater, 'request', side_effect=[
                BytesIO(json.dumps(data).encode()), BytesIO(b'installer')]):
            updater.fetch(self.folder, Event())
        self.assertTrue((self.folder / 'pending.json').exists())
        path = updater.checked_setup(self.folder, data)
        path.write_bytes(b'changed')
        self.assertIsNone(updater.checked_setup(self.folder, data))

    def test_bad_download_never_becomes_pending(self):
        with patch.object(updater, 'request', side_effect=[
                BytesIO(json.dumps(self.manifest()).encode()), BytesIO(b'changed')]):
            with self.assertRaises(ValueError):
                updater.fetch(self.folder, Event())
        self.assertEqual(list(self.folder.iterdir()), [])
