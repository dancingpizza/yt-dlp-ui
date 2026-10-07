import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from urllib.parse import urlsplit
from .components import ComponentPaths, Emit, check_cancel
from .errors import VideoError
from .paths import safe_filename
from .processes import run_process

@dataclass(frozen=True)
class Quality:
    height: int
    label: str
    selector: str
    compatible: bool

@dataclass(frozen=True)
class VideoInfo:
    id: str
    title: str
    qualities: list[Quality]
    recommended_index: int


def validate_url(url: str) -> str:
    url = url.strip()
    try:
        parts = urlsplit(url)
        if parts.scheme not in ('http','https') or not parts.hostname or parts.username or parts.password or any(c.isspace() for c in url):
            raise ValueError()
        _ = parts.port
    except ValueError:
        raise VideoError('Вставьте ссылку на видео. Она должна начинаться с https://.') from None
    return url


def video_from_metadata(data: dict) -> VideoInfo:
    if data.get('_type') in ('playlist','multi_video') or 'entries' in data:
        raise VideoError('Вставьте ссылку на отдельное видео, а не на весь плейлист.')
    if data.get('is_live') or data.get('live_status') == 'is_live':
        raise VideoError('Трансляция ещё идёт. Попробуйте скачать видео после её завершения.')
    formats = [f for f in data.get('formats',[]) if not f.get('has_drm')
               and re.fullmatch(r'[\w.-]+',str(f.get('format_id','')))]
    audios = [f for f in formats if f.get('vcodec') == 'none' and f.get('acodec') not in (None,'none')]
    def rank(f): return (f.get('abr') or 0, f.get('tbr') or 0, f.get('fps') or 0)
    compatible_audio = [f for f in audios if str(f.get('acodec','')).startswith(('mp4a','aac'))]
    best_audio = max(audios,key=rank,default=None)
    aac = max(compatible_audio,key=rank,default=None)
    by_height = {}
    for f in formats:
        height = f.get('height')
        if not isinstance(height,(int,float)) or height <= 0 or f.get('vcodec') in (None,'none'): continue
        combined = f.get('acodec') not in (None,'none')
        audio = None if combined else (aac if str(f['vcodec']).startswith(('avc1','h264')) and aac else best_audio)
        if not combined and audio is None: continue
        compatible = (str(f['vcodec']).startswith(('avc1','h264')) and
                      (str(f.get('acodec','')).startswith(('mp4a','aac')) if combined else audio is aac and aac is not None))
        selector = str(f['format_id']) + (('+' + str(audio['format_id'])) if audio else '')
        score = (compatible, f.get('fps') or 0, f.get('tbr') or 0)
        height = int(height)
        if height not in by_height or score > by_height[height][0]:
            by_height[height] = (score,selector,compatible)
    if not by_height: raise VideoError('Не удалось найти видео со звуком. Возможно, оно недоступно.')
    qualities=[]
    for height, (_,selector,compatible) in sorted(by_height.items(),reverse=True):
        if height <= 480: label='Меньше размер файла'
        elif height <= 1080: label='Хорошее качество'
        else: label='Максимальное качество'
        label += f' · {height}p'
        if not compatible: label += ' · исходный формат'
        qualities.append(Quality(height,label,selector,compatible))
    recommended_height = max((h for h in by_height if h <= 1080),default=min(by_height))
    recommended = next(i for i,q in enumerate(qualities) if q.height == recommended_height)
    q = qualities[recommended]
    qualities[recommended] = Quality(q.height,q.label + ' — рекомендуется',q.selector,q.compatible)
    return VideoInfo(str(data.get('id') or 'video'),str(data.get('title') or 'Видео'),qualities,recommended)


def base_args(components: ComponentPaths) -> list[str]:
    return [str(components.ytdlp),'--ignore-config','--no-playlist','--encoding','utf-8',
            '--no-js-runtimes','--js-runtimes',f'deno:{components.deno}',
            '--ffmpeg-location',str(components.ffmpeg),'--no-warnings']


def inspect_video(url: str, components: ComponentPaths, cancel: Event) -> VideoInfo:
    output = run_process(base_args(components)+['--dump-single-json','--skip-download','--',validate_url(url)],cancel,timeout=120)
    try: data = json.loads(output)
    except ValueError: raise VideoError('Не удалось прочитать информацию о видео. Попробуйте ещё раз.') from None
    return video_from_metadata(data)


def download_video(url: str, video: VideoInfo, quality: Quality, components: ComponentPaths,
                   destination: Path, emit: Emit, cancel: Event) -> Path:
    url = validate_url(url)
    destination.mkdir(parents=True,exist_ok=True)
    basename = safe_filename(video.title,video.id)
    if any(p.is_file() and p.stem == basename for p in destination.iterdir()):
        raise VideoError('Это видео уже скачано. Нажмите «Открыть папку с видео».')
    with tempfile.TemporaryDirectory(prefix='.download-',dir=destination) as temp:
        folder = Path(temp)
        final=[]
        def on_line(line):
            if line.startswith('VYFILE:'):
                try: final.append(Path(json.loads(line[7:])))
                except (ValueError,TypeError): pass
            elif line.startswith('VYPROGRESS:'):
                try:
                    info=json.loads(line[11:])
                    total=info.get('total_bytes') or info.get('total_bytes_estimate')
                    percent=info.get('downloaded_bytes',0)*100/total if total else None
                    emit({'type':'progress','percent':percent})
                except (ValueError,TypeError,ZeroDivisionError): pass
            elif line.startswith('VYPROCESS:'):
                emit({'type':'status','message':'Подготавливаем видео…'})
                emit({'type':'progress','percent':None})
        args = base_args(components)+['--newline','--no-simulate','--progress','--progress-delta','0.3',
            '--progress-template','download:VYPROGRESS:%(progress)j',
            '--progress-template','postprocess:VYPROCESS:%(progress.status)s',
            '--print','after_move:VYFILE:%(filepath)j',
            '--no-overwrites','-f',quality.selector,
            '--merge-output-format','mp4' if quality.compatible else 'mkv',
            '-o',str(folder / 'video.%(ext)s'),'--',url]
        run_process(args,cancel,on_line=on_line)
        check_cancel(cancel)
        if not final: raise VideoError('Не удалось сохранить видео. Попробуйте ещё раз.')
        source=final[-1].resolve()
        if not source.is_relative_to(folder.resolve()) or not source.is_file() or source.stat().st_size == 0:
            raise VideoError('Не удалось найти готовое видео')
        target=destination/(basename+source.suffix)
        try:
            publish_completed(source,target,cancel)
        except FileExistsError:
            raise VideoError('Это видео уже скачано. Нажмите «Открыть папку с видео».') from None
        emit({'type':'progress','percent':100})
        return target


def publish_completed(source: Path, target: Path, cancel: Event) -> None:
    check_cancel(cancel)
    with source.open('rb+') as stream:
        os.fsync(stream.fileno())
    check_cancel(cancel)
    if sys.platform == 'win32':
        # Windows rename is atomic on the same filesystem and refuses overwrite.
        os.rename(source,target)
    else:
        # POSIX rename would overwrite; hard-link publication is atomic/exclusive.
        os.link(source,target)
        source.unlink()
