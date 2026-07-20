from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

log = logging.getLogger('whatsapp.llm')


@dataclass
class ToolCall:
    name: str
    args: dict[str, Any]


@dataclass
class LLMResponse:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)


class LLMError(Exception):
    def __init__(self, message: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.retryable = retryable


class LLMClient(Protocol):
    def generate(self, history: list[dict], tools: list[dict] | None = None) -> LLMResponse: ...


class GeminiClient:
    """Wraps langchain-google-genai ChatGoogleGenerativeAI with retry."""

    def __init__(
        self,
        api_key: str,
        model: str,
        temperature: float = 0.4,
        max_retries: int = 2,
    ) -> None:
        from langchain_google_genai import ChatGoogleGenerativeAI
        self.model = ChatGoogleGenerativeAI(
            model=model,
            google_api_key=api_key,
            temperature=temperature,
        )
        self.max_retries = max_retries

    def generate(self, history: list[dict], tools: list[dict] | None = None) -> LLMResponse:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                log.info('gemini invoke attempt=%d history_msgs=%d tools=%d',
                         attempt + 1, len(history), len(tools or []))
                bound = self.model.bind_tools(tools) if tools else self.model
                start = time.monotonic()
                msg = bound.invoke(history)
                log.info('gemini OK latency_ms=%d tool_calls=%d text_chars=%d',
                         int((time.monotonic() - start) * 1000),
                         len(getattr(msg, 'tool_calls', []) or []),
                         len(msg.content or ''))
                tool_calls = [
                    ToolCall(name=tc['name'], args=tc.get('args', {}))
                    for tc in getattr(msg, 'tool_calls', [])
                ]
                return LLMResponse(text=msg.content or '', tool_calls=tool_calls)
            except Exception as exc:
                log.error('gemini error attempt=%d err=%s: %s',
                          attempt + 1, type(exc).__name__, exc)
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))
        raise LLMError(str(last_exc), retryable=True)


class FakeLLM:
    """Test double -- returns queued responses in order."""

    def __init__(self) -> None:
        self._queue: list[LLMResponse] = []
        self.calls: list[dict] = []

    def queue_response(self, resp: LLMResponse) -> None:
        self._queue.append(resp)

    def generate(self, history: list[dict], tools: list[dict] | None = None) -> LLMResponse:
        self.calls.append({'history': history, 'tools': tools})
        if not self._queue:
            raise LLMError('no queued response', retryable=False)
        return self._queue.pop(0)
