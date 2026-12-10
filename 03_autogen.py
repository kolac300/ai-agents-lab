"""AutoGen (AgentChat): агенты разговаривают друг с другом, пока не сработает условие остановки.
Запуск:  uv run 03_autogen.py
"""
import asyncio
import os

from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.conditions import MaxMessageTermination, TextMentionTermination
from autogen_agentchat.teams import RoundRobinGroupChat
from autogen_agentchat.ui import Console
from autogen_core.models import ModelInfo
from autogen_ext.models.anthropic import AnthropicChatCompletionClient
from dotenv import load_dotenv

import shop

load_dotenv()


def make_client() -> AnthropicChatCompletionClient:
    # AutoGen 0.7.5 в режиме поддержки и не умеет возвращать модели её thinking-блоки,
    # поэтому здесь модель без thinking по умолчанию (Sonnet 4.6), а не Opus 5.5.
    client = AnthropicChatCompletionClient(
        model=os.getenv("AUTOGEN_MODEL", "claude-sonnet-4-6"),
        max_tokens=4096,
        model_info=ModelInfo(vision=True, function_calling=True, json_output=False, structured_output=False, family="unknown"),
    )
    # AutoGen всегда шлёт temperature, а актуальная версия Claude API этот параметр отклоняет — убираем его.
    create = client._client.messages.create

    async def create_without_temperature(**kwargs):
        kwargs.pop("temperature", None)
        return await create(**kwargs)

    client._client.messages.create = create_without_temperature
    return client


async def main() -> None:
    client = make_client()

    # Инструмент — обычная функция: схема берётся из type hints и docstring.
    writer = AssistantAgent(
        "writer",
        model_client=client,
        tools=[shop.search_products],
        reflect_on_tool_use=True,  # после вызова инструмента ответить текстом, а не сырым результатом
        system_message="You write product page copy for an online store. Check the catalog tool for facts. "
        "When the critic gives feedback, post a revised version.",
    )
    critic = AssistantAgent(
        "critic",
        model_client=client,
        system_message="You are a strict e-commerce editor. Give at most 3 concrete fixes. "
        "If the text is ready to publish, reply with exactly: APPROVE",
    )

    # Команда: агенты говорят по кругу. Остановка — слово APPROVE или лимит сообщений.
    team = RoundRobinGroupChat(
        [writer, critic],
        termination_condition=TextMentionTermination("APPROVE", sources=["critic"]) | MaxMessageTermination(8),
    )
    await Console(team.run_stream(task="Write a 60-word product description for the Canvas Day Backpack."))
    await client.close()


if __name__ == "__main__":
    asyncio.run(main())
