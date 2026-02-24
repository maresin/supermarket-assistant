import asyncio
import os
import sys
import logging
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn
from contextlib import asynccontextmanager

from mcp_server import mcp, shutdown
from host import SupermarketHost

load_dotenv()
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Глобальные переменные для хоста
host = None

class Query(BaseModel):
    query: str

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Код при старте
    global host
    hf_token = os.getenv("HF_TOKEN")
    if not hf_token:
        logger.error("HF_TOKEN не найден")
        sys.exit(1)
    
    host = SupermarketHost(hf_token)
    await host.connect(mcp)
    logger.info("Сервер готов к работе")
    
    yield
    
    # Код при завершении
    await host.disconnect()
    shutdown()
    logger.info("Соединения закрыты")

# Создаем FastAPI приложение
app = FastAPI(lifespan=lifespan)

# Разрешаем CORS для Electron
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/query")
async def process_query(query: Query):
    """Обработка запроса от интерфейса"""
    try:
        logger.info(f"Получен запрос: {query.query}")
        result = await host.process_query(query.query)
        return {"response": result}
    except Exception as e:
        logger.error(f"Ошибка: {e}")
        return {"response": "Произошла внутренняя ошибка"}

@app.get("/health")
async def health():
    return {"status": "ok"}

if __name__ == "__main__":
    # Запускаем сервер
    port = int(os.getenv("PORT", 3000))
    # uvicorn.run(app, host="127.0.0.1", port=port)
    uvicorn.run(app, host="0.0.0.0", port=port)