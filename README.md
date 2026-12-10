# AI Agents Lab

One online store, three agent frameworks. A small web app that runs the same kind of job (an AI agent
working with store data) on **LangChain**, **CrewAI** and **AutoGen**, and shows every step the agents
take as it happens: tool calls, tool results, messages between agents.

| Tab | Framework | What happens |
| --- | --- | --- |
| Support chat | LangChain | One agent with tools and conversation memory answers questions about orders and products. |
| Promo email | CrewAI | An analyst picks in-stock products, then a copywriter turns the findings into an email. |
| Product copy | AutoGen | A writer drafts a product description and a critic sends it back until it approves. |

The agents read the store through two functions in [shop.py](shop.py): `search_products` and
`get_order_status`. They work on built-in demo data, or on a real Shopify store through the Admin API
(read-only: products and orders, no customer names, emails or addresses).

How a request travels through the app is drawn in [docs/architecture.html](docs/architecture.html)
(the same page opens in the app under "How it works").

## Run it

You need [uv](https://docs.astral.sh/uv/).

```
git clone https://github.com/kolac300/ai-agents-lab
cd ai-agents-lab
cp .env.example .env      # then put a model key into .env
uv run uvicorn app.main:app --port 8000
```

Open http://127.0.0.1:8000.

## Settings

Everything is set in `.env`; [.env.example](.env.example) explains each line.

- **Model.** A free Gemini key is enough (`GEMINI_API_KEY`). If `ANTHROPIC_API_KEY` is set, Claude is used instead.
  The choice is made in one place, [app/llm.py](app/llm.py).
- **Store.** Leave `SHOPIFY_STORE` empty for demo data. For a real store, create an app in the Shopify
  Dev Dashboard with the scopes `read_products` and `read_orders`, give it Protected customer data
  (level 1), install it on the store, and put the store domain, client ID and client secret into `.env`.
- **Password.** Set `APP_PASSWORD` before you put the app on the internet. The browser then asks for a
  login and password; any login works, only the password is checked.

## Files

```
app/main.py      web server: three endpoints, each streams agent steps as JSON lines
app/llm.py       which model each framework uses
app/support.py   LangChain scenario
app/promo.py     CrewAI scenario
app/review.py    AutoGen scenario
app/static/      the web page
shop.py          store data and the two agent tools
01_*.py … 03_*.py  the first console experiments with each framework (they need a Claude key)
```
