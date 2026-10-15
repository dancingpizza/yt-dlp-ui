# Компоненты приложения

Интерфейс собирается вместе с Python и Tcl/Tk. Инструменты скачивания загружаются
отдельно из публичных релизов и сохраняются в пользовательской папке приложения.

- Python: PSF License, https://docs.python.org/3/license.html
- Tcl/Tk: BSD-style license, https://www.tcl-lang.org/software/tcltk/license.html
- PyInstaller: GPL-2.0-or-later с исключением для распространяемых приложений,
  https://pyinstaller.org/en/stable/license.html
- yt-dlp: Unlicense; официальный Windows executable также содержит сторонние
  библиотеки с собственными лицензиями. Исходники, лицензии и уведомления:
  https://github.com/yt-dlp/yt-dlp и https://github.com/yt-dlp/yt-dlp/blob/master/THIRD_PARTY_LICENSES
- Deno: MIT и лицензии включённых компонентов,
  https://github.com/denoland/deno/blob/main/LICENSE.md
- FFmpeg/FFprobe: используем сборку win64-gpl из yt-dlp/FFmpeg-Builds.
  Условия GPL и соответствующие исходники/конфигурация сборки:
  https://github.com/yt-dlp/FFmpeg-Builds и https://ffmpeg.org/legal.html
  Оригинальные лицензии из архива сохраняются рядом с установленными файлами.
- macOS: FFmpeg/FFprobe загружаются из eugeneware/ffmpeg-static для текущей
  архитектуры. Лицензия и описание сборки сохраняются рядом с инструментами.
  Публикация бинарников, сведения об исходниках и сборке:
  https://github.com/eugeneware/ffmpeg-static/releases и
  https://github.com/eugeneware/ffmpeg-static.

Приложение хранит ссылку на конкретный release tag и источник скачивания в
manifest.json установленной версии. Изменение версии инструмента может менять
набор его сторонних компонентов; сведения издателя относятся к конкретному релизу.
