#!/bin/bash
# Локально раздаёт общий пак network/hypetrain-pack.zip с мака по сети (порт 8765), чтобы
# тестировать модели без пуша в GitHub (не ломая рабочий VPS).
# Запуск в фоне: screen -dmS packtest ./serve-test.sh
# Остановка:     screen -S packtest -X quit
cd "$(dirname "$0")/../network"
exec python3 -I -m http.server 8765 --bind 0.0.0.0
