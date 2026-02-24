import sqlite3
from typing import Annotated
from pydantic import Field
from fastmcp import FastMCP
import json
import os
from create_db import DatabaseCreator


DB_PATH = "supermarket_demo.db"

# При запуске сервера
if not os.path.exists(DB_PATH):
    print("База данных не найдена. Создаю...")    
    DatabaseCreator(db_path=DB_PATH).create()

# Создаем MCP сервер
mcp = FastMCP("supermarket-db")

# Подключение к БД
conn = sqlite3.connect(DB_PATH, check_same_thread=False)
conn.row_factory = sqlite3.Row

@mcp.tool()
def get_db_schema() -> str:
    '''Получение структуры базы данных товаров продовольственного магазина'''
    cursor = conn.cursor()
    schema = {}
    
    tables = cursor.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    
    for table in tables:
        table_name = table[0]
        columns = cursor.execute(f"PRAGMA table_info({table_name})").fetchall()
        schema[table_name] = [{"name": col[1], "type": col[2]} for col in columns]
        
        # Добавляем примеры данных
        try:
            samples = cursor.execute(f"SELECT * FROM {table_name} LIMIT 2").fetchall()
            if samples:
                schema[table_name + "_samples"] = [
                    {desc[0]: row[i] for i, desc in enumerate(cursor.description)}
                    for row in samples
                ]
        except:
            pass
    
    return json.dumps(schema, ensure_ascii=False, default=str)

@mcp.tool()
def execute_sql(
    query: Annotated[str, Field(description="SQL-запрос (только SELECT)")]
) -> str:
    '''Выполнение SQL-запроса к базе данных'''
    
    if not query.strip().upper().startswith("SELECT"):
        return json.dumps({"success": False, "error": "Разрешены только SELECT запросы"})
    
    try:
        cursor = conn.cursor()
        cursor.execute(query)
        columns = [desc[0] for desc in cursor.description]
        rows = cursor.fetchall()
        return json.dumps({
            "success": True, 
            "columns": columns, 
            "rows": [list(row) for row in rows], 
            "count": len(rows)
        }, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"success": False, "error": str(e)})

def shutdown():
    conn.close()