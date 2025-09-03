#!/bin/bash
set -e

echo "===>> Running PulseAudio in user-mode wo dbus"
pulseaudio --disallow-exit --disable-shm --exit-idle-time=-1 -vvv &
sleep 3

echo "===>> Adding Virtual Sink and set it as default"
pactl load-module module-null-sink sink_name=vsink
pactl set-default-sink vsink
sleep 3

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
sleep 3
#  --use-fake-device-for-media-stream \

# Запускаем бота
#uv run python /app/server.py
echo "R"
exec uv run python /app/bot.py
