"""Provider-agnostic LLM factory with retry and fallback support."""

from __future__ import annotations

import logging
from typing import Optional, Type, TypeVar

from langchain_core.language_models.chat_models import BaseChatModel
from pydantic import BaseModel

from app.config import Settings, get_settings


logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


def build_chat_model(
    settings: Optional[Settings] = None,
    use_fallback: bool = False,
    temperature: float = 0.1,
) -> BaseChatModel:
    """Construct the configured LangChain chat model (Groq, Gemini, or OpenAI)."""
    cfg = settings or get_settings()
    provider = cfg.llm_provider.lower().strip()

    if provider == "groq":
        from langchain_groq import ChatGroq

        model_name = cfg.groq_fallback_model if use_fallback else cfg.groq_model
        return ChatGroq(
            api_key=cfg.groq_api_key,
            model=model_name,
            temperature=temperature,
            max_retries=1,
            timeout=30.0,
        )

    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            google_api_key=cfg.gemini_api_key,
            model=cfg.gemini_model,
            temperature=temperature,
            max_retries=2,
        )

    if provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            api_key=cfg.openai_api_key,
            model=cfg.openai_model,
            temperature=temperature,
            max_retries=2,
            timeout=45.0,
        )

    raise ValueError(f"Unsupported LLM_PROVIDER: {cfg.llm_provider}")


def invoke_structured_with_fallback(
    schema: Type[T],
    messages: list[Any],
    settings: Optional[Settings] = None,
    temperature: float = 0.1,
    prefer_fallback: bool = False,
) -> tuple[Optional[T], list[str]]:
    """Invoke structured output on primary LLM, retrying once and falling back to fallback model."""
    cfg = settings or get_settings()
    errors: list[str] = []

    if not cfg.has_llm_credentials:
        return None, ["LLM API key is missing in .env; falling back to deterministic engine."]

    attempts = (
        [("batch_fast", True), ("batch_retry", False)]
        if prefer_fallback
        else [("primary", False), ("primary_retry", False), ("fallback", True)]
    )

    for label, use_fb in attempts:
        try:
            llm = build_chat_model(cfg, use_fallback=use_fb, temperature=temperature)
            if cfg.llm_provider.lower().strip() == "groq":
                import json
                from langchain_core.messages import SystemMessage

                if prefer_fallback:
                    schema_hint = '{"items": [{"posting_id": "<id>", "skills": ["Skill1", "Skill2"]}]}'
                else:
                    schema_hint = json.dumps(schema.model_json_schema())
                augmented = list(messages)
                augmented[0] = SystemMessage(
                    content=(
                        f"{getattr(messages[0], 'content', '')}\n\n"
                        f"Return ONLY valid JSON matching this schema (no markdown fences):\n{schema_hint}"
                    )
                )
                structured_llm = llm.with_structured_output(schema, method="json_mode")
                result = structured_llm.invoke(augmented)
            else:
                structured_llm = llm.with_structured_output(schema)
                result = structured_llm.invoke(messages)

            if isinstance(result, schema):
                return result, errors
            if isinstance(result, dict):
                return schema.model_validate(result), errors
            errors.append(f"LLM {label} returned unexpected type {type(result).__name__}")
        except Exception as exc:
            err_msg = f"LLM structured call ({label}) failed: {type(exc).__name__}: {str(exc)[:180]}"
            logger.warning(err_msg)
            errors.append(err_msg)

    return None, errors
