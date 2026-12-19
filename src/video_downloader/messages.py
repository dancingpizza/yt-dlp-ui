from urllib.error import HTTPError, URLError

from .components import ComponentError
from .errors import VideoError


def friendly_error(error: Exception, *, updating: bool = False) -> str:
    if updating:
        if isinstance(error, HTTPError) and error.code in (403, 429):
            return 'GitHub ограничил доступ к обновлениям. Можно скачивать видео как обычно.'
        return 'Обновление не удалось. Можно продолжить скачивание с текущей версией.'
    if isinstance(error, HTTPError):
        if error.code in (403, 429):
            return f'GitHub ограничил доступ к файлам (код {error.code}). Попробуйте позже или через другую сеть.'
        if error.code == 404:
            return 'Файл обновления больше не доступен на GitHub. Нажмите «Повторить».'
        return f'GitHub не смог выдать файл (код {error.code}). Попробуйте позже.'
    if isinstance(error, TimeoutError) or isinstance(getattr(error, 'reason', None), TimeoutError):
        return 'GitHub не ответил вовремя. Нажмите «Повторить».'
    if isinstance(error,VideoError):
        details = error.details.lower()
        if any(x in details for x in ('no space left', 'disk full', 'not enough space', 'errno 28')):
            return 'На диске недостаточно места. Освободите место и нажмите «Повторить».'
        if 'not a bot' in details or 'not a robot' in details:
            return 'YouTube просит подтвердить, что вы не робот. Откройте вход в YouTube вверху окна и войдите через Firefox.'
        if 'http error 429' in details or 'too many requests' in details:
            return 'YouTube временно ограничил запросы. Попробуйте позже.'
        if 'http error 403' in details:
            return 'YouTube отказал в скачивании. Заново откройте ссылку в приложении или попробуйте позже.'
        if 'requested format is not available' in details:
            return 'Выбранное качество недоступно. Откройте ссылку заново и выберите другое качество.'
        if 'private video' in details or 'members-only' in details:
            return 'Автор ограничил доступ к видео. Выберите общедоступное видео.'
        if 'confirm your age' in details or 'age-restricted' in details:
            return 'YouTube требует подтверждения возраста. Откройте видео в браузере.'
        if 'sign in' in details or 'login required' in details:
            return 'YouTube просит войти в аккаунт. Проверьте, открывается ли видео в браузере без входа.'
        if 'cookies' in details:
            return 'YouTube не принял запрос приложения. Проверьте доступ к YouTube в браузере и повторите позже.'
        if any(x in details for x in ('unavailable','not available','removed','404')):
            return 'Это видео недоступно. Проверьте ссылку или выберите другое видео.'
        if any(x in details for x in ('timed out','unable to download','network','name resolution')):
            return 'Не удалось подключиться к сайту. Проверьте интернет и нажмите «Повторить».'
        return str(error)
    if isinstance(error,URLError):
        return 'Не удалось связаться с GitHub. Проверьте подключение и нажмите «Повторить».'
    if isinstance(error,PermissionError):
        return 'Не получается сохранить файл. Проверьте доступ к папке и нажмите «Повторить».'
    if isinstance(error,OSError) and error.errno == 28:
        return 'На диске недостаточно места. Освободите место и нажмите «Повторить».'
    if isinstance(error,ComponentError): return str(error)
    return 'Не удалось завершить действие. Нажмите «Повторить». Если ошибка повторится, пришлите снимок экрана разработчику.'
