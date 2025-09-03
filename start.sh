#!/bin/bash
set -e

# Запускаем PulseAudio в user-mode без dbus
echo "1"
pulseaudio --disallow-exit --disable-shm --exit-idle-time=-1 -vvv &
sleep 5

echo "2"
pactl load-module module-null-sink sink_name=vsink
pactl set-default-sink vsink
sleep 5

# Запускаем Chrome в фоне с дебаг-портом
echo "3"
xvfb-run -a --server-args="-screen 0 1920x1080x24" google-chrome \
  --remote-debugging-port=9222 \
  --user-data-dir=/app/data/chrome-profile \
  --no-sandbox \
  --disable-dev-shm-usage \
  --autoplay-policy=no-user-gesture-required \
  --use-fake-ui-for-media-stream \
  about:blank &
sleep 5
#  --use-fake-device-for-media-stream \

# Запускаем бота
#uv run python /app/server.py
echo "4"
uv run python /app/bot.py
