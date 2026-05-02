from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.agents.common._helpers import llm_call


class FakeResponse:
    """Simulates a LiteLLM response object."""

    class _Usage:
        prompt_tokens = 100
        completion_tokens = 50

    class _Choice:
        class _Message:
            content = "Hello from LLM"

        message = _Message()

    usage = _Usage()
    choices = [_Choice()]


@pytest.fixture
def mock_acompletion():
    with patch("litellm.acompletion") as mock:
        mock.return_value = FakeResponse()
        yield mock


async def test_llm_call_backward_compat(mock_acompletion):
    """Calling with (model, system, user) builds messages from system+user."""
    result = await llm_call("test-model", "You are helpful", "Hello")

    assert result == "Hello from LLM"
    call_kwargs = mock_acompletion.call_args.kwargs
    assert call_kwargs["model"] == "test-model"
    assert call_kwargs["messages"] == [
        {"role": "system", "content": "You are helpful"},
        {"role": "user", "content": "Hello"},
    ]


async def test_llm_call_with_messages_param(mock_acompletion):
    """When messages is provided, it is passed through directly."""
    custom_messages = [
        {"role": "system", "content": "Custom system"},
        {"role": "user", "content": "First question"},
        {"role": "assistant", "content": "First answer"},
        {"role": "user", "content": "Second question"},
    ]

    result = await llm_call(
        "test-model",
        "ignored system",
        "ignored user",
        messages=custom_messages,
    )

    assert result == "Hello from LLM"
    call_kwargs = mock_acompletion.call_args.kwargs
    assert call_kwargs["model"] == "test-model"
    assert call_kwargs["messages"] == custom_messages


async def test_llm_call_with_messages_positional(mock_acompletion):
    """Messages can be passed positionally as the 4th argument."""
    custom_messages = [
        {"role": "system", "content": "Positional test"},
        {"role": "user", "content": "Does this work?"},
    ]

    result = await llm_call("test-model", "ignored", "ignored", custom_messages)

    assert result == "Hello from LLM"
    call_kwargs = mock_acompletion.call_args.kwargs
    assert call_kwargs["messages"] == custom_messages


async def test_llm_call_messages_none_is_backward_compat(mock_acompletion):
    """When messages=None (default), system+user are used."""
    result = await llm_call(
        "test-model",
        "system prompt",
        "user prompt",
        messages=None,
    )

    assert result == "Hello from LLM"
    call_kwargs = mock_acompletion.call_args.kwargs
    assert call_kwargs["messages"] == [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "user prompt"},
    ]
