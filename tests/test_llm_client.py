import pytest
from app.services.llm_client import LLMClient, FakeLLM, LLMResponse, ToolCall, LLMError


def test_fake_llm_returns_queued_response():
    llm = FakeLLM()
    llm.queue_response(LLMResponse(text='Hola', tool_calls=[]))
    resp = llm.generate(history=[])
    assert resp.text == 'Hola'


def test_fake_llm_raises_when_queue_empty():
    llm = FakeLLM()
    with pytest.raises(LLMError):
        llm.generate(history=[])


def test_llm_error_is_retryable_flag():
    err = LLMError('boom', retryable=True)
    assert err.retryable is True
