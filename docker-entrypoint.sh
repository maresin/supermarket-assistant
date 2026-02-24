#!/bin/bash

# Запускаем Python-бэкенд в фоне
echo "🚀 Starting Python backend..."
python main.py &

# Даем бэкенду пару секунд на инициализацию
sleep 3

# Запускаем Electron-фронтенд
echo "🖥️ Starting Electron frontend..."
npm start