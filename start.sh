#!/bin/bash
set -e

#cd /app

echo "===>> Running PulseAudio in user-mode wo dbus"
pulseaudio --disallow-exit --disable-shm --exit-idle-time=-1 &
sleep 3

echo "===>> Adding Virtual Sink and set it as default"
pactl load-module module-null-sink sink_name=vsink
pactl set-default-sink vsink
sleep 3

# Запускаем Chrome в фоне с дебаг-портом
echo "===>> Start Chrome"
xvfb-run -a --server-args="-screen 0 1920x1080x24" google-chrome \
  --remote-debugging-port=9222 \
  --user-data-dir=/app/data/chrome-profile \
  --no-sandbox \
  --disable-dev-shm-usage \
  --autoplay-policy=no-user-gesture-required \
  --use-fake-ui-for-media-stream \
  --lang=en-US \
  --accept-lang=en-US,en \
  about:blank &
sleep 5

# Запускаем бота как Python модуль
echo "===>> Start bot"
exec uv run python3 -m app.main
