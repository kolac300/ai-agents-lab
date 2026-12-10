"""CrewAI: команда из ролей. Agent = кто, Task = что сделать, Crew = в каком порядке.
Запуск:  uv run 02_crewai.py
"""
import os

from dotenv import load_dotenv

load_dotenv()  # до импорта crewai: в .env выключена телеметрия

from crewai import LLM, Agent, Crew, Process, Task  # noqa: E402
from crewai.tools import tool  # noqa: E402

import shop  # noqa: E402

llm = LLM(model=f"anthropic/{os.getenv('MODEL', 'claude-opus-5-5')}", max_tokens=16000)


@tool("search_products")
def search_products(query: str) -> str:
    """Search the store catalog by a keyword (title or tag). Returns matching products with price and stock."""
    return shop.search_products(query)


# Агент описывается ролью, целью и "бэкстори" — из них CrewAI собирает системный промпт.
analyst = Agent(
    role="Merchandising Analyst",
    goal="Find which products are worth promoting right now based on real catalog data",
    backstory="You work for an eco-friendly online store and only trust data from the catalog tool.",
    tools=[search_products],
    llm=llm,
    verbose=True,
)

copywriter = Agent(
    role="Email Copywriter",
    goal="Turn the analyst's findings into a short promotional email",
    backstory="You write friendly, concrete emails and never mention products that are out of stock.",
    llm=llm,
    verbose=True,
)

research = Task(
    description="Look up products tagged '{tag}' in the catalog. Pick the ones in stock and note price and stock level.",
    expected_output="A bullet list of in-stock products with sku, title, price and stock, plus one line on which to feature.",
    agent=analyst,
)

email = Task(
    description="Write a promotional email (subject + body under 120 words) featuring the products the analyst selected.",
    expected_output="An email with a subject line and a body.",
    agent=copywriter,
    context=[research],  # результат первой задачи попадает во вторую
)

crew = Crew(agents=[analyst, copywriter], tasks=[research, email], process=Process.sequential, verbose=True)

if __name__ == "__main__":
    result = crew.kickoff(inputs={"tag": "eco"})  # {tag} подставляется в описания задач
    print("\n=== Result ===\n" + result.raw)
