# Используем официальный образ Python как базовый
FROM python:3.11-slim-bullseye

# Устанавливаем Node.js и ВСЕ необходимые системные зависимости для Electron
RUN apt-get update && apt-get install -y --no-install-recommends \
    # Node.js и npm
    curl \
    && curl -fsSL https://deb.nodesource.com/setup_20.x | bash - \
    && apt-get install -y nodejs \
    # Полный набор библиотек для Electron/X11
    libgtk-3-0 \
    libnss3 \
    libxss1 \
    libasound2 \
    libxtst6 \
    libxrandr2 \
    libatk-bridge2.0-0 \
    libdrm2 \
    libgbm1 \
    libxkbcommon0 \
    libx11-xcb1 \
    libxcb1 \
    libxcb-dri3-0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrender1 \
    libxxf86vm1 \
    libgl1-mesa-glx \
    libgl1-mesa-dri \
    libglib2.0-0 \
    # Для GTK модулей
    libcanberra-gtk3-module \
    # Для DBus
    dbus \
    dbus-x11 \
    # Очистка кэша
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Создаем директорию для DBus (чтобы избежать ошибки)
RUN mkdir -p /run/dbus

# Устанавливаем рабочую директорию
WORKDIR /app

# Копируем файлы с зависимостями
COPY requirements.txt package.json package-lock.json* ./

# Устанавливаем Python-зависимости
RUN pip install --no-cache-dir -r requirements.txt

# Устанавливаем Node.js-зависимости
RUN npm install

# Копируем весь остальной код
COPY . .

# Делаем скрипт исполняемым
RUN chmod +x docker-entrypoint.sh

# Запускаем
CMD ["./docker-entrypoint.sh"]