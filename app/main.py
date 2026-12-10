"""Веб-приложение: три сценария на трёх фреймворках за одним API.
Запуск:  uv run uvicorn app.main:app --reload
"""
import base64
import json
import os
import secrets
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

load_dotenv()  # до импорта crewai: в .env выключена телеметрия

from fastapi import FastAPI, HTTPException, Request  # noqa: E402
from fastapi.responses import FileResponse, Response, StreamingResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

import shop  # noqa: E402
from app import llm, promo, review, support  # noqa: E402

app = FastAPI(title="AI Agents Lab")


@app.middleware("http")
async def password_gate(request: Request, call_next):
    """Если в .env задан APP_PASSWORD, браузер спросит логин и пароль (логин любой)."""
    password = os.getenv("APP_PASSWORD", "")
    if password:
        scheme, _, encoded = request.headers.get("Authorization", "").partition(" ")
        try:
            given = base64.b64decode(encoded).decode().partition(":")[2]
        except ValueError:
            given = ""
        if scheme.lower() != "basic" or not secrets.compare_digest(given.encode(), password.encode()):
            return Response(status_code=401, headers={"WWW-Authenticate": 'Basic realm="AI Agents Lab"'})
    return await call_next(request)


class SupportRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str = Field(min_length=1, max_length=64)


class PromoRequest(BaseModel):
    tag: str = Field(min_length=1, max_length=40)
    tone: Literal["friendly", "premium", "playful", "urgent"] = "friendly"


class ReviewRequest(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    words: int = Field(default=60, ge=30, le=150)


def stream(events) -> StreamingResponse:
    """Отдаёт события агента по одному JSON в строке, пока он работает."""

    async def lines():
        try:
            load_dotenv(override=True)  # ключ могли вписать уже после старта сервера
            llm.provider()  # без ключа модели сразу понятная ошибка
            async for event in events:
                yield json.dumps(event, ensure_ascii=False) + "\n"
        except Exception as error:  # ошибка должна дойти до интерфейса, а не оборвать поток молча
            text = str(error) if type(error) is RuntimeError else f"{type(error).__name__}: {error}"
            yield json.dumps({"type": "error", "text": text}, ensure_ascii=False) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson")


@app.get("/api/catalog")
def catalog():
    load_dotenv(override=True)  # данные Shopify могли вписать уже после старта сервера
    try:
        return shop.catalog()
    except RuntimeError as error:
        raise HTTPException(502, str(error)) from None


@app.post("/api/support")
def support_chat(body: SupportRequest):
    return stream(support.run(body.message, body.session_id))


@app.post("/api/promo")
def promo_email(body: PromoRequest):
    return stream(promo.run(body.tag, body.tone))


@app.post("/api/review")
def product_copy(body: ReviewRequest):
    return stream(review.run(body.title, body.words))


@app.get("/how-it-works", include_in_schema=False)
def how_it_works():
    return FileResponse(Path(__file__).parent.parent / "docs" / "architecture.html")


app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="static")
