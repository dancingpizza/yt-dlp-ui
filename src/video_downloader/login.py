"""An opt-in Firefox profile solely for YouTube, separate from normal browsing."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.parse import urlsplit

from .errors import VideoError


def firefox():
    if sys.platform == 'win32':
        for key in ('ProgramW6432', 'ProgramFiles', 'ProgramFiles(x86)', 'LOCALAPPDATA'):
            if os.environ.get(key):
                path = Path(os.environ[key]) / 'Mozilla Firefox' / 'firefox.exe'
                if path.is_file():
                    return path
    elif sys.platform == 'darwin':
        for root in (Path('/Applications'), Path.home() / 'Applications'):
            path = root / 'Firefox.app/Contents/MacOS/firefox'
            if path.is_file():
                return path
    else:
        return shutil.which('firefox')


def open_login(profile):
    browser = firefox()
    if not browser:
        raise VideoError('Для входа установите Firefox с сайта mozilla.org и повторите попытку.')
    profile.mkdir(parents=True, exist_ok=True, mode=0o700)
    subprocess.Popen([str(browser), '-no-remote', '-profile', str(profile.resolve()),
                      'https://www.youtube.com/'])


def session_args(url, profile):
    if profile is None:
        return []
    parts = urlsplit(url)
    if parts.scheme != 'https' or parts.hostname not in (
            'youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com', 'youtu.be'):
        return []
    if not (profile / 'cookies.sqlite').is_file():
        raise VideoError('Войдите на YouTube в открытом окне Firefox, закройте его и нажмите «Повторить».')
    return ['--cookies-from-browser', 'firefox:' + str(profile.resolve())]
