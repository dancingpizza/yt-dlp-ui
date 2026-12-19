"""Signed Windows updates. A failed check never blocks video downloads."""
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from threading import Event, Thread

from .components import request
from .state import load_state, save_state
from .version import VERSION

REPO = 'dancingpizza/yt-dlp-ui-releases'
BASE = f'https://github.com/{REPO}/releases'
PUBLIC_KEY = bytes.fromhex('573eb1da5ab8fe29683e029283a9c09d7bf1c263f17d294d5be7797e98b65ed0')
LIMIT = 200 * 1024 * 1024
log = logging.getLogger(__name__)


def verify(data):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    version, digest = data['version'], data['sha256']
    if not re.fullmatch(r'[0-9]{1,8}(\.[0-9]{1,8}){2}', version) or not re.fullmatch('[0-9a-f]{64}', digest):
        raise ValueError('Invalid update metadata')
    payload = f'VideosYouTube-Windows-x64/{version}/{digest}'.encode()
    Ed25519PublicKey.from_public_bytes(PUBLIC_KEY).verify(bytes.fromhex(data['signature']), payload)
    if tuple(map(int, version.split('.'))) <= tuple(map(int, VERSION.split('.'))):
        return None
    return version, digest


def checked_setup(folder, data):
    release = verify(data)
    if release:
        version, digest = release
        path = folder / f'Setup-{version}.exe'
        if path.is_file() and path.stat().st_size <= LIMIT:
            with path.open('rb') as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() == digest:
                    return path
    return None


def fetch(folder, stop):
    with request(BASE + '/latest/download/update.json') as response:
        data = json.loads(response.read(8192))
    release = verify(data)
    if not release or stop.is_set():
        return
    version, digest = release
    folder.mkdir(parents=True, exist_ok=True)
    if not checked_setup(folder, data):
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            path = Path(tmp) / 'setup.part'
            checksum = hashlib.sha256()
            with request(BASE + f'/download/v{version}/Setup.exe') as response, path.open('wb') as out:
                while chunk := response.read(256 * 1024):
                    if stop.is_set():
                        return
                    if out.tell() + len(chunk) > LIMIT:
                        raise ValueError('Oversized update')
                    out.write(chunk)
                    checksum.update(chunk)
            if checksum.hexdigest() != digest:
                raise ValueError('Invalid installer checksum')
            os.replace(path, folder / f'Setup-{version}.exe')
    save_state(folder / 'pending.json', data)


class Updates:
    def __init__(self, root):
        self.folder = root / 'updates'
        self.stop = Event()
        self.enabled = sys.platform == 'win32' and getattr(sys, 'frozen', False)
        if self.enabled:
            Thread(target=self.run, daemon=True).start()

    def run(self):
        while not self.stop.is_set():
            try:
                fetch(self.folder, self.stop)
            except Exception as error:
                log.warning('Update check failed: %s', type(error).__name__)
            self.stop.wait(86400)

    def finish(self):
        self.stop.set()
        if not self.enabled:
            return
        try:
            data = load_state(self.folder / 'pending.json')
            setup = checked_setup(self.folder, data) if data else None
            if setup:
                installed = Path(os.environ['LOCALAPPDATA']) / 'Programs' / 'VideosYouTube'
                if Path(sys.executable).parent.resolve() == installed.resolve():
                    subprocess.Popen([str(setup), '/VERYSILENT', '/SUPPRESSMSGBOXES',
                                      '/NORESTART', '/NOCLOSEAPPLICATIONS', '/SP-'],
                                     cwd=self.folder, env={**os.environ, 'PYINSTALLER_RESET_ENVIRONMENT': '1'})
                else:
                    # Portable users only receive the installer, never a silent installation.
                    os.startfile(self.folder)
        except Exception as error:
            log.warning('Update launch failed: %s', type(error).__name__)
