"""Промо-письмо на CrewAI: аналитик отбирает товары, копирайтер пишет письмо."""
import asyncio

from crewai import Agent, Crew, Process, Task
from crewai.tools import tool

import shop
from app import llm as models


def _build_crew(emit) -> Crew:
    llm = models.crewai_model()

    @tool("search_products")
    def search_products(query: str) -> str:
        """Search the store catalog by a keyword (title or tag). Returns matching products with price and stock."""
        emit({"type": "tool_call", "who": "Merchandising Analyst", "name": "search_products", "args": {"query": query}})
        result = shop.search_products(query)
        emit({"type": "tool_result", "name": "search_products", "text": result})
        return result

    analyst = Agent(
        role="Merchandising Analyst",
        goal="Find which products are worth promoting right now based on real catalog data",
        backstory="You work for an online store and only trust data from the catalog tool.",
        tools=[search_products],
        llm=llm,
    )
    copywriter = Agent(
        role="Email Copywriter",
        goal="Turn the analyst's findings into a short promotional email",
        backstory="You write concrete emails and never mention products that are out of stock.",
        llm=llm,
    )
    research = Task(
        description="Look up products matching '{tag}' in the catalog. Pick the ones in stock and note price and stock level.",
        expected_output="A bullet list of in-stock products with sku, title, price and stock, plus one line on which to feature.",
        agent=analyst,
        callback=lambda out: emit({"type": "message", "who": "Merchandising Analyst", "text": out.raw}),
    )
    email = Task(
        description="Write a promotional email (subject + body under 120 words) featuring the products "
        "the analyst selected. Tone: {tone}.",
        expected_output="An email with a subject line and a body.",
        agent=copywriter,
        context=[research],
        callback=lambda out: emit({"type": "final", "who": "Email Copywriter", "text": out.raw}),
    )
    # max_rpm: у бесплатного Gemini лимит 15 запросов в минуту — CrewAI сам притормозит, а не упадёт с ошибкой 429.
    return Crew(agents=[analyst, copywriter], tasks=[research, email], process=Process.sequential, max_rpm=10)


async def run(tag: str, tone: str):
    # CrewAI работает синхронно, поэтому запускаем его в потоке и передаём события через очередь.
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def emit(event) -> None:
        loop.call_soon_threadsafe(queue.put_nowait, event)

    def work() -> None:
        try:
            _build_crew(emit).kickoff(inputs={"tag": tag, "tone": tone})
        finally:
            emit(None)

    worker = asyncio.create_task(asyncio.to_thread(work))
    while (event := await queue.get()) is not None:
        yield event
    await worker  # пробрасывает ошибку из потока, если она была
