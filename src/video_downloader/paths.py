import ctypes
import os
import re
import sys
import uuid
from pathlib import Path


def _windows_desktop() -> Path:
    class GUID(ctypes.Structure):
        _fields_ = [('data1', ctypes.c_uint32), ('data2', ctypes.c_uint16),
                    ('data3', ctypes.c_uint16), ('data4', ctypes.c_ubyte * 8)]
    guid = GUID.from_buffer_copy(uuid.UUID('B4BFCC3A-DB2C-424C-B029-7FE99A87C641').bytes_le)
    shell = ctypes.WinDLL('shell32', use_last_error=True)
    ole = ctypes.WinDLL('ole32', use_last_error=True)
    shell.SHGetKnownFolderPath.argtypes = [ctypes.POINTER(GUID), ctypes.c_uint32,
                                          ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    shell.SHGetKnownFolderPath.restype = ctypes.c_long
    ole.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    value = ctypes.c_void_p()
    result = shell.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(value))
    if result != 0:
        raise OSError('Не удалось найти рабочий стол Windows')
    try:
        return Path(ctypes.wstring_at(value))
    finally:
        ole.CoTaskMemFree(value)


def desktop_dir() -> Path:
    return _windows_desktop() if sys.platform == 'win32' else Path.home() / 'Desktop'


def app_dir() -> Path:
    if os.environ.get('LOCALAPPDATA'):
        return Path(os.environ['LOCALAPPDATA']) / 'VideosYouTube'
    if sys.platform == 'darwin':
        return Path.home() / 'Library' / 'Application Support' / 'VideosYouTube'
    return Path.home() / '.local' / 'share' / 'VideosYouTube'


def safe_filename(title: str, video_id: str) -> str:
    def clean(value: str) -> str:
        return re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_', value).strip().rstrip('. ')
    identifier = clean(video_id)[:40] or 'video'
    name = clean(title) or 'Видео'
    return f'{name[:145-len(identifier)]} [{identifier}]'
