FROM debian:stable-slim

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONUNBUFFERED=1

# Системные пакеты
RUN apt update && apt install -y \
    wget curl pulseaudio ffmpeg python3 python3-pip xvfb \
    libnss3 libxss1 libasound2 fonts-liberation

# Google Chrome
RUN wget https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
RUN dpkg -i google-chrome-stable_current_amd64.deb || apt -f install -y

# Установим uv (до переключения пользователя)
RUN pip install uv --break-system-packages

# Скопируем файлы зависимостей uv
COPY pyproject.toml uv.lock ./

# Установим зависимости с помощью uv
RUN uv sync --frozen

WORKDIR /app
COPY ./app /app
COPY ./transcriber /transcriber
VOLUME /app/data

COPY start.sh /start.sh
RUN chmod +x /start.sh
ENTRYPOINT ["/start.sh"]