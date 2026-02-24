import json
import aiohttp
import asyncio
from fastmcp import Client
import logging

logger = logging.getLogger(__name__)

class SupermarketHost:
    """Хост MCP-приложения - управляет клиентом и LLM"""
    
    def __init__(self, hf_token: str):
        self.hf_token = hf_token
        self.api_url = "https://router.huggingface.co/v1/chat/completions"
        # self.model = "Qwen/Qwen3-Coder-30B-A3B-Instruct:scaleway"
        # self.model = "meta-llama/Llama-3.1-70B-Instruct:scaleway"
        self.model = "deepseek-ai/DeepSeek-R1-0528:together"
        self.mcp_client = None
        self.tools = None
        self.tools_json = None
        self.context = []
        
    async def connect(self, mcp_server):
        """Подключение к MCP серверу"""
        self.mcp_client = await Client(mcp_server).__aenter__()
        self.tools = await self.mcp_client.list_tools()
        self.tools_json = self._convert_tools_to_json()
        logger.info(f"Хост: подключен к MCP серверу, {len(self.tools)} инструментов")
        
    async def disconnect(self):
        """Отключение от MCP сервера"""
        if self.mcp_client:
            await self.mcp_client.__aexit__(None, None, None)
            
    def _convert_tools_to_json(self):
        """Конвертация инструментов в формат HF API"""
        tools_json = []
        for tool in self.tools:
            tools_json.append({
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": {
                        "type": "object",
                        "properties": tool.inputSchema.get('properties', {}),
                        "required": tool.inputSchema.get('required', []),
                    },
                },
            })
        return tools_json
    
    def _get_prompt(self, case: str) -> str:
        """Системные промпты"""
        prompts = {
            "initial": """Ты - AI-помощник в продовольственном магазине. 
Твоя задача - помогать покупателям находить информацию о товарах в базе данных.
Покупатель может указать несколько товаров в своем запросе.
Для получения информации о товарах используй доступные инструменты.
Отвечай вежливо и по-русски.

Warning! 
Названия товаров в пользовательском запросе могут содержать ошибки и опечатки, названия товаров будут содержать падежные окончания. 
Для составления правильных запросов к БД тебе потребуется понять о каких товарах идет речь.
Тебе нужно подобрать самое вероятное название исходя из контекста запроса или предложить уточнить название.

АНАЛИЗ ЗАПРОСА:
- Определи, о каких товарах идет речь (один или несколько);
- Исправь очевидные опечатки и ошибки в названиях товаров;
- Продумай возможные варианты названий в базе данных.

ПОИСК ИНФОРМАЦИИ:
- Делай отдельные SQL запросы для каждого товара (или группы однотипных);
- Используй LIKE с % для гибкого поиска;
- При пустом результате используй более гибкий поисковый паттерн (с короткими именами, разными написаниями);
- Если у тебя не получается найти нужный товар, то можешь сделать более общий запрос по товарам, 
а потом выбрать из списка наиболее подходящий;
- После каждого запроса фильтруй результаты - оставляй только релевантное искомому товару.

ОБРАБОТКА ОШИБОК:
- Если SQL запрос вернул синтаксическую ошибку - проанализируй её и исправь запрос;
- При повторных ошибках по одному товару (3+ раз) - прекрати попытки по нему.

ФОРМИРОВАНИЕ ОТВЕТА:
- Только после того, как обработаны все товары из запроса;
- Для найденных товаров: цена, наличие, местоположение;
- Для ненайденных: предложи альтернативы из той же категории;
- При частичных результатах: укажи, что нашли, а что нет.""",
            
            "error": "Извините, произошла техническая ошибка. Пожалуйста, попробуйте позже.",

            "tools": """Используя полученную информацию от инструментов, 
ты можешь либо сформулировать ответ покупателю на его запрос,
либо запросить дополнительную информацию с помощью имеющихся инструментов.""",

            "final": "Сформулируй окончательный ответ покупателю на основе всей полученной информации."
        }
        return prompts.get(case, prompts['error'])
    
    async def _query_llm(self, messages):
        """Запрос к LLM"""
        headers = {"Authorization": f"Bearer {self.hf_token}"}
        
        payload = {
            "messages": messages,
            "model": self.model,
            "tools": self.tools_json
        }
        
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.api_url,
                    headers=headers,
                    json=payload,
                    timeout=aiohttp.ClientTimeout(total=30)
                ) as response:
                    
                    if response.status == 200:
                        data = await response.json()
                        return data["choices"][0]["message"]
                    else:
                        logger.error(f"API Error {response.status}")
                        return {"role": "assistant", "content": f"Ошибка API", "tool_calls": []}
        except Exception as e:
            logger.error(f"Connection error: {str(e)}")
            return {"role": "assistant", "content": f"Ошибка соединения", "tool_calls": []}
    
    async def _call_tool(self, tool_name: str, arguments: dict):
        """Вызов инструмента MCP"""
        try:
            response = await self.mcp_client.call_tool(name=tool_name, arguments=arguments)
            if response.content and len(response.content) > 0:
                return response.content[0].text
            return "Инструмент вернул пустой результат"
        except Exception as e:
            logger.error(f"Ошибка вызова {tool_name}: {e}")
            return f"ERROR: {str(e)}"
    
    async def process_query(self, user_query: str) -> str:
        """Обработка запроса пользователя"""
        self.context = [
            {'role': 'system', 'content': self._get_prompt('initial')},
            {'role': 'user', 'content': user_query}
        ]
        
        error_counter = 0
        max_iterations = 15
        iteration = 0
        
        while iteration < max_iterations:
            iteration += 1
            
            answer = await self._query_llm(self.context)
            tool_calls = answer.get('tool_calls', [])
            
            if not tool_calls:
                content = answer.get('content')
                if content and content.strip():
                    return content
                return self._get_prompt('error')
            
            for tool_call in tool_calls:
                tool_name = tool_call['function']['name']
                tool_call_id = tool_call.get('id', f"call_{iteration}")
                
                try:
                    tool_args = json.loads(tool_call['function']['arguments'])
                except json.JSONDecodeError:
                    tool_args = {}
                
                response_text = await self._call_tool(tool_name, tool_args)
                
                self.context.append({
                    'role': 'assistant',
                    'content': None,
                    'tool_calls': [tool_call]
                })
                self.context.append({
                    'role': 'tool',
                    'tool_call_id': tool_call_id,
                    'name': tool_name,
                    'content': response_text
                })
                
                if response_text.startswith("ERROR:"):
                    error_counter += 1
                    if error_counter >= 3:
                        return self._get_prompt('error')
                else:
                    error_counter = 0
            
            self.context.append({'role': 'system', 'content': self._get_prompt('tools')})
        
        return "Извините, не удалось обработать запрос."