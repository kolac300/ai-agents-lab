"""LangChain: (A) цепочка prompt | model | parser, (B) агент с инструментами.
Запуск:  uv run 01_langchain.py
"""
import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_anthropic import ChatAnthropic
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.tools import tool

import shop

load_dotenv()

# Модель — обычный объект. Его можно подменить на другого провайдера, остальной код не изменится.
model = ChatAnthropic(model=os.getenv("MODEL", "claude-opus-5-5"), max_tokens=16000)


def part_a_chain() -> None:
    """LCEL: оператор | склеивает шаги в конвейер. Вход — dict, выход — строка."""
    prompt = ChatPromptTemplate.from_messages([
        ("system", "You write concise e-commerce copy. Max 2 sentences."),
        ("human", "Write a product description for: {title}. Tone: {tone}."),
    ])
    chain = prompt | model | StrOutputParser()
    print(chain.invoke({"title": "Recycled Fleece Hoodie", "tone": "warm, playful"}))


def part_b_agent() -> None:
    """Агент: модель сама решает, какие инструменты вызвать и в каком порядке."""
    # @tool берёт имя, docstring и type hints функции и делает из них схему инструмента.
    tools = [tool(shop.search_products), tool(shop.get_order_status)]
    agent = create_agent(
        model,
        tools=tools,
        system_prompt="You are a support agent for an online store. Use the tools; never invent data.",
    )
    question = "Where is my order #1001? Also, do you have any eco accessories in stock?"
    # stream_mode='updates' показывает каждый шаг: вызов инструмента -> результат -> ответ.
    for step in agent.stream({"messages": [{"role": "user", "content": question}]}, stream_mode="updates"):
        for update in step.values():
            for message in (update or {}).get("messages", []):
                message.pretty_print()


if __name__ == "__main__":
    print("=== A. Chain ===")
    part_a_chain()
    print("\n=== B. Agent with tools ===")
    part_b_agent()
