#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ "$(uname -m)" != arm64 ]]; then
  echo 'This build configuration requires Apple Silicon.' >&2
  exit 1
fi
"${PYTHON:-python3}" -m PyInstaller packaging/macos.spec --clean --noconfirm
stage="$(mktemp -d "$PWD/build/dmg-stage.XXXXXX")"
trap 'rm -rf "$stage"' EXIT
ditto 'dist/Videos YouTube.app' "$stage/Videos YouTube.app"
ln -s /Applications "$stage/Applications"
cat > "$stage/Как установить.txt" <<'EOF'
Видео с Ютуба — macOS 11 и новее, Mac с Apple Silicon (M1 и новее).

Перетащите Videos YouTube в Applications («Программы»).
Откройте приложение из папки «Программы».

Эта сборка не подписана Developer ID и не заверена Apple.
Если macOS блокирует первое открытие, после попытки запуска откройте
«Системные настройки» → «Конфиденциальность и безопасность» → «Всё равно открыть».

При первом запуске нужен интернет: приложение подготовит инструменты скачивания.
Python, Homebrew и терминал не нужны. При запросе доступа к рабочему столу
разрешите его для сохранения видео в папку «Видео с Ютуба».

Вставьте ссылку → «Выбрать качество и язык» → «Скачать видео».
EOF
hdiutil create -volname 'Видео с Ютуба' -srcfolder "$stage" -ov -format UDZO \
  'dist/Videos YouTube-macOS-arm64.dmg'
hdiutil verify 'dist/Videos YouTube-macOS-arm64.dmg'
