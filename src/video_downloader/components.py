"""Private, versioned tool downloads. Active versions switch atomically."""
import contextlib
import hashlib
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from urllib.error import HTTPError
import zipfile
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from typing import Callable
from .state import load_state, save_state

Emit = Callable[[dict], None]

class ComponentError(Exception):
    pass

class Cancelled(Exception):
    pass

@dataclass(frozen=True)
class ComponentPaths:
    ytdlp: Path
    ffmpeg: Path
    ffprobe: Path
    deno: Path

TOOLS = {
    'ytdlp': ('yt-dlp/yt-dlp', 'yt-dlp.exe', ('yt-dlp.exe',)),
    'ffmpeg': ('yt-dlp/FFmpeg-Builds', 'ffmpeg-master-latest-win64-gpl.zip', ('ffmpeg.exe', 'ffprobe.exe')),
    'deno': ('denoland/deno', 'deno-x86_64-pc-windows-msvc.zip', ('deno.exe',)),
}


def macos_tools(machine: str | None = None) -> dict:
    machine = machine or platform.machine()
    if machine not in ('arm64', 'x86_64'):
        raise ComponentError('Этот процессор Mac пока не поддерживается.')
    arch = 'arm64' if machine == 'arm64' else 'x64'
    deno_arch = 'aarch64' if machine == 'arm64' else 'x86_64'
    return {
        'ytdlp': ('yt-dlp/yt-dlp', 'yt-dlp_macos', ('yt-dlp',)),
        'ffmpeg': ('eugeneware/ffmpeg-static', f'ffmpeg-darwin-{arch}', ('ffmpeg', 'ffprobe')),
        'deno': ('denoland/deno', f'deno-{deno_arch}-apple-darwin.zip', ('deno',)),
    }


def update_due(last_success: float | None, now: float) -> bool:
    return (not isinstance(last_success, (float, int)) or not math.isfinite(last_success)
            or now < last_success or now - last_success >= 86400)


def check_cancel(cancel: Event) -> None:
    if cancel.is_set(): raise Cancelled()


def request(url: str):
    if not url.startswith('https://'):
        raise ComponentError('Небезопасный адрес обновления')
    return urllib.request.urlopen(urllib.request.Request(url, headers={
        'User-Agent': 'VideosYouTube/0.1', 'Accept': 'application/vnd.github+json'
    }), timeout=20)


def release_assets(repo: str, tag: str, page: str) -> dict:
    # Only construct download URLs for the requested publisher and release.
    prefix = f'/{repo}/releases/download/{tag}/'
    assets = []
    for row in page.split('</li>'):
        link = re.search(r'href="' + re.escape(prefix) + r'([A-Za-z0-9._+-]+)"', row)
        digest = re.search(r'sha256:([0-9a-f]{64})\b', row)
        if link and digest:
            name = link[1]
            assets.append(dict(name=name, id=digest[1], digest=digest[0],
                               browser_download_url='https://github.com' + prefix + name))
    if not assets:
        raise ComponentError('GitHub не показал контрольные суммы файлов. Повторите позже.')
    return {'tag_name': tag, 'assets': assets}


def get_release(repo: str) -> dict:
    try:
        with request(f'https://api.github.com/repos/{repo}/releases/latest') as response:
            return json.load(response)
    except HTTPError as error:
        if error.code not in (403, 429):
            raise
        error.close()
    base = f'https://github.com/{repo}/releases'
    with request(base + '/latest') as response:
        tag = response.geturl().removeprefix(base + '/tag/')
    if not re.fullmatch(r'[a-zA-Z0-9._+-]+', tag) or tag in ('.', '..'):
        raise ComponentError('Не удалось определить версию на GitHub. Повторите позже.')
    with request(base + '/expanded_assets/' + tag) as response:
        return release_assets(repo, tag, response.read().decode('utf-8'))


def download_file(url: str, target: Path, emit: Emit, cancel: Event) -> None:
    for attempt in range(2):
        check_cancel(cancel)
        try:
            with request(url) as response, target.open('wb') as stream:
                total = int(response.headers.get('Content-Length', '0'))
                size = 0
                last_emit = 0.0
                while True:
                    check_cancel(cancel)
                    chunk = response.read(256 * 1024)
                    if not chunk: break
                    stream.write(chunk)
                    size += len(chunk)
                    if time.monotonic() - last_emit > .15:
                        emit({'type': 'progress', 'percent': size * 100 / total if total else None})
                        last_emit = time.monotonic()
                if total and size != total: raise ComponentError('Загрузка прервана')
            return
        except (OSError, ComponentError):
            if attempt: raise
            if cancel.wait(1): raise Cancelled()


def safe_extract(archive: Path, target: Path, cancel: Event) -> None:
    target.mkdir(parents=True, exist_ok=True)
    root = target.resolve()
    with zipfile.ZipFile(archive) as zipped:
        for item in zipped.infolist():
            check_cancel(cancel)
            normalized = item.filename.replace('\\', '/')
            dest = (root / normalized).resolve()
            if not dest.is_relative_to(root) or ':' in normalized or (item.external_attr >> 16) & 0o170000 == 0o120000:
                raise ComponentError('Некорректный архив обновления')
            if item.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                with zipped.open(item) as source, dest.open('wb') as out:
                    while chunk := source.read(256 * 1024):
                        check_cancel(cancel)
                        out.write(chunk)


@contextlib.contextmanager
def component_lock(root: Path):
    root.mkdir(parents=True, exist_ok=True)
    with (root / 'components.lock').open('a+b') as lock:
        lock.seek(0)
        lock.write(b'0')
        lock.flush()
        lock.seek(0)
        try:
            if sys.platform == 'win32':
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ComponentError('Приложение уже открыто. Вернитесь в первое окно.') from exc
        try:
            yield
        finally:
            lock.seek(0)
            if sys.platform == 'win32':
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock, fcntl.LOCK_UN)


def verify_executable(path: Path) -> None:
    flag = '-version' if path.name in ('ffmpeg.exe', 'ffprobe.exe', 'ffmpeg', 'ffprobe') else '--version'
    result = subprocess.run([str(path), flag], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, timeout=120 if sys.platform == 'darwin' else 20,
                            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
    if result.returncode != 0: raise ComponentError('Не удалось проверить обновление')


def _checksum(asset: dict, release: dict, folder: Path, emit: Emit, cancel: Event) -> str | None:
    digest = asset.get('digest') or ''
    if digest.startswith('sha256:'): return digest[7:]
    name = asset['name']
    for candidate in release['assets']:
        if candidate['name'] in (name + '.sha256sum', 'SHA2-256SUMS', 'checksums.sha256'):
            dest = folder / 'checksum.txt'
            download_file(candidate['browser_download_url'], dest, emit, cancel)
            for line in dest.read_text(encoding='utf-8').splitlines():
                parts = line.split()
                if parts and re.fullmatch(r'[a-fA-F0-9]{64}', parts[0]):
                    if len(parts) == 1 or Path(parts[-1].lstrip('*')).name == name:
                        return parts[0].lower()
            raise ComponentError('Не удалось прочитать контрольную сумму обновления')
    return None


class ComponentManager:
    def __init__(self, root: Path, tools: dict | None = None):
        self.root = root
        self.tools = tools if tools is not None else TOOLS
        self.state_path = root / 'state.json'
        self.last_verified = None

    def current(self) -> ComponentPaths | None:
        state = load_state(self.state_path)
        return self._paths_for(state.get('components'))

    def _paths_for(self, entries) -> ComponentPaths | None:
        if not isinstance(entries, dict): return None
        files = {}
        try:
            for key, (_, _, expected) in self.tools.items():
                record = entries[key]
                directory = (self.root / record['directory']).resolve()
                if not directory.is_relative_to(self.root.resolve()): return None
                for name in expected:
                    path = directory / name
                    if not path.is_file(): return None
                    files[name] = path
            def tool_file(key):
                return files[self.tools[key][2][0]]
            probe = files['ffprobe'] if 'ffprobe' in files else files['ffprobe.exe']
            return ComponentPaths(tool_file('ytdlp'), tool_file('ffmpeg'), probe, tool_file('deno'))
        except (KeyError, TypeError, OSError): return None

    def due(self) -> bool:
        return update_due(load_state(self.state_path).get('last_check'), time.time())

    def ensure_ready(self, emit: Emit, cancel: Event) -> ComponentPaths:
        self.last_verified = None
        current = self.current()
        healthy = False
        if current:
            try:
                self._verify_paths(current, cancel)
                healthy = True
                self.last_verified = current
                if not self.due(): return current
            except (OSError, subprocess.SubprocessError, ComponentError):
                pass
        if not healthy:
            with component_lock(self.root):
                state = load_state(self.state_path)
                previous = self._paths_for(state.get('previous_components'))
                if previous:
                    try:
                        self._verify_paths(previous, cancel)
                    except (OSError, subprocess.SubprocessError, ComponentError):
                        pass
                    else:
                        state['components'] = state['previous_components']
                        state['previous_components'] = {}
                        state['last_check'] = 0
                        save_state(self.state_path, state)
                        self.last_verified = previous
                        emit({'type': 'status', 'message': 'Восстановили рабочую версию приложения.'})
                        return previous
            return self._install(emit, cancel, force=True)
        return self.check_updates(emit, cancel)

    @staticmethod
    def _verify_paths(paths: ComponentPaths, cancel: Event) -> None:
        for path in (paths.ytdlp, paths.ffmpeg, paths.ffprobe, paths.deno):
            check_cancel(cancel)
            verify_executable(path)

    def prune_versions(self) -> None:
        # Main holds a separate lifetime lock: only one application can use tools.
        state = load_state(self.state_path)
        keep = set()
        for group in ('components', 'previous_components'):
            records = state.get(group, {})
            if isinstance(records, dict):
                for record in records.values():
                    if isinstance(record, dict) and isinstance(record.get('directory'), str):
                        keep.add((self.root / record['directory']).resolve())
        for staging in self.root.glob('prepare-*'):
            if staging.is_dir() and not staging.is_symlink():
                shutil.rmtree(staging, ignore_errors=True)
        for key in self.tools:
            parent = self.root / 'components' / key
            if parent.is_dir():
                for folder in parent.iterdir():
                    if folder.is_dir() and not folder.is_symlink() and folder.resolve() not in keep:
                        shutil.rmtree(folder, ignore_errors=True)

    def check_updates(self, emit: Emit, cancel: Event) -> ComponentPaths:
        return self._install(emit, cancel)

    def _install(self, emit: Emit, cancel: Event, force: bool = False) -> ComponentPaths:
        with component_lock(self.root):
            self.prune_versions()
            try:
                return self._install_locked(emit, cancel, force)
            finally:
                self.prune_versions()

    def _install_locked(self, emit: Emit, cancel: Event, force: bool) -> ComponentPaths:
        state = load_state(self.state_path)
        active = state.get('components', {})
        if not isinstance(active, dict): active = {}
        pending = dict(active)
        for key, (repo, asset_name, expected) in self.tools.items():
            check_cancel(cancel)
            emit({'type': 'status', 'message': {'ytdlp': 'Проверяем инструмент скачивания…',
                  'ffmpeg': 'Проверяем обработку видео…', 'ffprobe': 'Проверяем чтение видео…', 'deno': 'Проверяем поддержку YouTube…'}[key]})
            release = get_release(repo)
            asset = next((a for a in release['assets'] if a['name'] == asset_name), None)
            if not asset: raise ComponentError('Нужный компонент пока недоступен. Попробуйте позже.')
            # The HTML listing has no numeric asset ID. Use the same identity on both paths.
            digest = asset.get('digest') or ''
            identity = digest.removeprefix('sha256:') if digest else str(asset['id'])
            version = re.sub(r'[^a-zA-Z0-9._-]', '_', str(release['tag_name'])) + '-' + identity
            record = active.get(key, {})
            if not isinstance(record, dict): record = {}
            directory = self.root / 'components' / key / version
            installed = (self.root / record.get('directory', '')).resolve()
            if (not force and installed.is_relative_to(self.root.resolve())
                    and all((installed / name).is_file() for name in expected)):
                if record.get('version') == version:
                    continue
                # Existing installations used numeric IDs. Keep their verified files.
                manifest = load_state(installed / 'manifest.json')
                if (digest and manifest.get('sha256') == identity
                        and manifest.get('asset') == asset_name and manifest.get('repo') == repo):
                    continue
            emit({'type': 'updating'})
            emit({'type': 'status', 'message': {'ytdlp': 'Загружаем инструмент скачивания…',
                  'ffmpeg': 'Загружаем обработку видео…', 'ffprobe': 'Загружаем чтение видео…', 'deno': 'Загружаем поддержку YouTube…'}[key]})
            with tempfile.TemporaryDirectory(prefix='prepare-', dir=self.root) as temp:
                staging = Path(temp)
                archive = staging / asset_name
                checksum = _checksum(asset, release, staging, emit, cancel)
                download_file(asset['browser_download_url'], archive, emit, cancel)
                if checksum:
                    with archive.open('rb') as stream:
                        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
                    if actual != checksum: raise ComponentError('Обновление загрузилось с ошибкой. Попробуйте ещё раз.')
                extracted = staging / 'extracted'
                if asset_name.endswith('.zip'):
                    safe_extract(archive, extracted, cancel)
                else:
                    extracted.mkdir()
                    shutil.copy2(archive, extracted / expected[0])
                # The macOS publisher releases FFmpeg and FFprobe as separate binaries.
                # Install them atomically in one directory so yt-dlp can find both.
                if asset_name.startswith('ffmpeg-darwin-'):
                    probe_name = asset_name.replace('ffmpeg-', 'ffprobe-', 1)
                    probe_asset = next((a for a in release['assets'] if a['name'] == probe_name), None)
                    if not probe_asset: raise ComponentError('В обновлении отсутствует FFprobe')
                    probe_checksum = _checksum(probe_asset, release, staging, emit, cancel)
                    probe_path = extracted / 'ffprobe'
                    download_file(probe_asset['browser_download_url'], probe_path, emit, cancel)
                    if not probe_checksum:
                        raise ComponentError('Не удалось проверить контрольную сумму FFprobe')
                    with probe_path.open('rb') as stream:
                        if hashlib.file_digest(stream, 'sha256').hexdigest() != probe_checksum:
                            raise ComponentError('Обновление загрузилось с ошибкой. Попробуйте ещё раз.')
                    for suffix in ('LICENSE', 'README'):
                        notice_name = asset_name.removeprefix('ffmpeg-') + '.' + suffix
                        notice = next((a for a in release['assets'] if a['name'] == notice_name), None)
                        if notice:
                            download_file(notice['browser_download_url'], extracted / suffix, emit, cancel)
                install = staging / 'install'
                install.mkdir()
                for name in expected:
                    matches = list(extracted.rglob(name))
                    if len(matches) != 1: raise ComponentError('В обновлении отсутствует нужный файл')
                    shutil.copy2(matches[0], install / name)
                    if sys.platform != 'win32':
                        (install / name).chmod(0o755)
                    check_cancel(cancel)
                    verify_executable(install / name)
                for name in ('LICENSE', 'COPYING', 'NOTICE'):
                    for source in extracted.rglob('*' + name + '*'):
                        if source.is_file(): shutil.copy2(source, install / source.name)
                (install / 'manifest.json').write_text(json.dumps({'repo': repo, 'tag': release['tag_name'], 'asset': asset_name, 'url': asset['browser_download_url'], 'sha256': checksum}, indent=2), encoding='utf-8')
                # Never modify a directory used by an existing process.
                directory.parent.mkdir(parents=True, exist_ok=True)
                if directory.exists():
                    directory = directory.with_name(version + '-' + str(time.time_ns()))
                os.replace(install, directory)
                pending[key] = {'version': version, 'directory': str(directory.relative_to(self.root))}
        check_cancel(cancel)
        if pending != active:
            state['previous_components'] = active
        state['components'] = pending
        state['last_check'] = time.time()
        save_state(self.state_path, state)
        paths = self.current()
        if not paths: raise ComponentError('Не удалось подготовить приложение')
        emit({'type': 'progress', 'percent': 100})
        self.last_verified = paths
        return paths
