FROM debian:stable-slim

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONUNBUFFERED=1
ENV LANG=en_US.UTF-8
ENV LANGUAGE=en_US:en
ENV LC_ALL=en_US.UTF-8

# Системные пакеты
RUN apt update && apt install -y \
    wget curl pulseaudio ffmpeg python3 python3-pip xvfb \
    libnss3 libxss1 libasound2 fonts-liberation locales

# Настройка английской локали
RUN sed -i '/en_US.UTF-8/s/^# //g' /etc/locale.gen && locale-gen

# Google Chrome
RUN wget https://dl.google.com/linux/direct/google-chrome-stable_current_amd64.deb
RUN dpkg -i google-chrome-stable_current_amd64.deb || apt -f install -y

# Установим uv (до переключения пользователя)
RUN pip install uv --break-system-packages

# Установим рабочую директорию
WORKDIR /

# Скопируем файлы зависимостей uv
COPY pyproject.toml uv.lock ./

# Установим зависимости с помощью uv
RUN uv sync --frozen

# Скопируем исходный код приложения
COPY ./app /app

# Volume для данных
VOLUME /app/data

COPY start.sh /start.sh
RUN chmod +x /start.sh
ENTRYPOINT ["/start.sh"]