"""Чат поддержки на LangChain: один агент с инструментами и памятью диалога."""
from functools import cache

from langchain.agents import create_agent
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver

import shop
from app import llm

SYSTEM_PROMPT = (
    "You are a support agent for an online store. Answer using the tools and never invent "
    "order or product data. Be brief and friendly. Reply in the customer's language."
)


@cache
def _agent():
    return create_agent(
        llm.langchain_model(),
        tools=[tool(shop.search_products), tool(shop.get_order_status)],
        system_prompt=SYSTEM_PROMPT,
        checkpointer=InMemorySaver(),  # история каждого диалога хранится по thread_id
    )


async def run(message: str, session_id: str):
    config = {"configurable": {"thread_id": session_id}}
    answer = ""
    stream = _agent().astream({"messages": [{"role": "user", "content": message}]}, config=config, stream_mode="updates")
    async for step in stream:
        for update in step.values():
            for msg in (update or {}).get("messages", []):
                if isinstance(msg, AIMessage):
                    for call in msg.tool_calls:
                        yield {"type": "tool_call", "who": "Support agent", "name": call["name"], "args": call["args"]}
                    text = str(msg.text).strip()
                    if text and msg.tool_calls:
                        yield {"type": "message", "who": "Support agent", "text": text}
                    elif text:
                        answer = text
                elif isinstance(msg, ToolMessage):
                    yield {"type": "tool_result", "name": msg.name, "text": str(msg.content)}
    yield {"type": "final", "who": "Support agent", "text": answer}
