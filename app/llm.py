"""Какая модель работает в приложении.
Есть ANTHROPIC_API_KEY — Claude (платно). Иначе GEMINI_API_KEY — Gemini на бесплатном тарифе.
Каждый фреймворк подключает модель по-своему, поэтому здесь три функции."""
import os

GEMINI_OPENAI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


def provider() -> str:
    if os.getenv("ANTHROPIC_API_KEY"):
        return "claude"
    if os.getenv("GEMINI_API_KEY"):
        return "gemini"
    raise RuntimeError("No model key. Add GEMINI_API_KEY (free) or ANTHROPIC_API_KEY to the .env file and try again.")


def _gemini_model() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


def name() -> str:
    """Название модели для интерфейса."""
    return os.getenv("MODEL", "claude-opus-5-5") if provider() == "claude" else _gemini_model()


def langchain_model():
    if provider() == "claude":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(model=os.getenv("MODEL", "claude-opus-5-5"), max_tokens=16000)
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(model=_gemini_model(), google_api_key=os.environ["GEMINI_API_KEY"])


def crewai_model():
    from crewai import LLM

    if provider() == "claude":
        return LLM(model=f"anthropic/{os.getenv('MODEL', 'claude-opus-5-5')}", max_tokens=16000)
    return LLM(model=f"gemini/{_gemini_model()}", api_key=os.environ["GEMINI_API_KEY"])


def autogen_client():
    from autogen_core.models import ModelInfo

    info = ModelInfo(vision=True, function_calling=True, json_output=False, structured_output=False, family="unknown")
    if provider() == "gemini":
        from autogen_ext.models.openai import OpenAIChatCompletionClient

        # У Gemini есть адрес, совместимый с OpenAI API, — AutoGen ходит в него своим OpenAI-клиентом.
        client = OpenAIChatCompletionClient(
            model=_gemini_model(), api_key=os.environ["GEMINI_API_KEY"], base_url=GEMINI_OPENAI_URL, model_info=info
        )
        # Gemini ждёт назад thought_signature у каждого вызова инструмента, а AutoGen её не сохраняет (API отвечает 400).
        # Google разрешает подставить специальное значение, которое отключает эту проверку.
        create = client._client.chat.completions.create

        async def create_with_signature(*args, **kwargs):
            for message in kwargs.get("messages", []):
                for call in message.get("tool_calls") or []:
                    call.setdefault("extra_content", {"google": {"thought_signature": "skip_thought_signature_validator"}})
            return await create(*args, **kwargs)

        client._client.chat.completions.create = create_with_signature
        return client

    from autogen_ext.models.anthropic import AnthropicChatCompletionClient

    # AutoGen 0.7.5 не возвращает модели её thinking-блоки, поэтому здесь модель без thinking по умолчанию.
    client = AnthropicChatCompletionClient(model=os.getenv("AUTOGEN_MODEL", "claude-sonnet-4-6"), max_tokens=4096, model_info=info)
    # AutoGen всегда шлёт temperature, а актуальная версия Claude API этот параметр отклоняет — убираем его.
    create = client._client.messages.create

    async def create_without_temperature(**kwargs):
        kwargs.pop("temperature", None)
        return await create(**kwargs)

    client._client.messages.create = create_without_temperature
    return client
