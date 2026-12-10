"""Описание товара на AutoGen: writer пишет, critic правит, пока не одобрит."""
import json

from autogen_agentchat.agents import AssistantAgent
from autogen_agentchat.base import TaskResult
from autogen_agentchat.conditions import MaxMessageTermination, TextMentionTermination
from autogen_agentchat.messages import TextMessage, ToolCallExecutionEvent, ToolCallRequestEvent
from autogen_agentchat.teams import RoundRobinGroupChat

import shop
from app import llm

MAX_MESSAGES = 8


async def run(title: str, words: int):
    client = llm.autogen_client()
    try:
        writer = AssistantAgent(
            "writer",
            model_client=client,
            tools=[shop.search_products],
            reflect_on_tool_use=True,
            system_message="You write product page copy for an online store. Check the catalog tool for facts and "
            "never invent specs the catalog does not give. When the critic gives feedback, post a revised version. "
            "Output only the description text.",
        )
        critic = AssistantAgent(
            "critic",
            model_client=client,
            system_message="You are a strict e-commerce editor. Give at most 3 concrete fixes to wording, length and "
            "clarity. Do not ask for product facts the writer has no source for. "
            "If the text is ready to publish, reply with exactly: APPROVE",
        )
        team = RoundRobinGroupChat(
            [writer, critic],
            termination_condition=TextMentionTermination("APPROVE", sources=["critic"]) | MaxMessageTermination(MAX_MESSAGES),
        )

        draft, approved = "", False
        async for item in team.run_stream(task=f"Write a {words}-word product description for: {title}."):
            if isinstance(item, ToolCallRequestEvent):
                for call in item.content:
                    yield {"type": "tool_call", "who": item.source, "name": call.name, "args": json.loads(call.arguments or "{}")}
            elif isinstance(item, ToolCallExecutionEvent):
                for result in item.content:
                    yield {"type": "tool_result", "name": result.name, "text": result.content}
            elif isinstance(item, TextMessage) and item.source in ("writer", "critic"):
                if item.source == "writer":
                    draft = item.content
                else:
                    approved = "APPROVE" in item.content
                yield {"type": "message", "who": item.source, "text": item.content}
            elif isinstance(item, TaskResult):
                note = "Approved by the critic" if approved else f"Stopped after {MAX_MESSAGES} messages without approval"
                yield {"type": "final", "who": "writer", "text": draft, "note": note}
    finally:
        await client.close()
