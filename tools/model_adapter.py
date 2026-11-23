"""Small model factory and response diagnostics for the current OpenAI-compatible API."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from smolagents import OpenAIServerModel


@dataclass(frozen=True)
class ModelProfile:
    reasoning_enabled: bool
    max_output_tokens: int | None = None


@dataclass(frozen=True)
class ProviderCapabilities:
    provider: str = "openai-compatible"
    reasoning_toggle: str | None = None
    reasoning_toggle_enabled_value: Any = None
    reasoning_toggle_disabled_value: Any = None
    reasoning_effort: bool = False
    max_output_tokens_parameter: str | None = None
    tool_calling: bool = True
    json_output: bool = True


@dataclass(frozen=True)
class ResponseDiagnostics:
    finish_reason: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    content_present: bool
    content_length: int
    reasoning_content_present: bool
    reasoning_content_length: int
    tool_call_count: int

    def safe_dict(self) -> dict[str, Any]:
        return {
            "finish_reason": self.finish_reason,
            "usage": {
                "prompt_tokens": self.prompt_tokens,
                "completion_tokens": self.completion_tokens,
                "total_tokens": self.total_tokens,
            },
            "content_present": self.content_present,
            "content_length": self.content_length,
            "reasoning_content_present": self.reasoning_content_present,
            "reasoning_content_length": self.reasoning_content_length,
            "tool_call_count": self.tool_call_count,
        }


def _coerce_config_value(value: str) -> Any:
    lower = value.strip().lower()
    if lower in {"true", "false"}:
        return lower == "true"
    if lower in {"null", "none"}:
        return None
    try:
        return int(value)
    except ValueError:
        pass
    # Provider switches such as extra_body need a dict, e.g. {"enable_thinking": false}.
    if value.strip()[:1] in {"{", "["}:
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            pass
    return value


def _reasoning_enabled() -> bool:
    return os.getenv("MODEL_REASONING_ENABLED", "false").strip().lower() in {"1", "true", "yes"}


def get_provider_capabilities() -> ProviderCapabilities:
    """Read only explicitly configured provider capabilities."""

    toggle = os.getenv("MODEL_REASONING_TOGGLE_PARAM", "").strip() or None
    enabled = os.getenv("MODEL_REASONING_ENABLED_VALUE")
    disabled = os.getenv("MODEL_REASONING_DISABLED_VALUE")
    max_tokens_parameter = os.getenv("MODEL_MAX_OUTPUT_TOKENS_PARAMETER", "max_tokens").strip() or None
    return ProviderCapabilities(
        reasoning_toggle=toggle,
        reasoning_toggle_enabled_value=_coerce_config_value(enabled) if enabled is not None else None,
        reasoning_toggle_disabled_value=_coerce_config_value(disabled) if disabled is not None else None,
        reasoning_effort=False,
        max_output_tokens_parameter=max_tokens_parameter,
    )


class OpenAICompatibleAdapter:
    def __init__(self, capabilities: ProviderCapabilities | None = None):
        self.capabilities = capabilities or get_provider_capabilities()

    def translate(self, profile: ModelProfile) -> dict[str, Any]:
        parameters: dict[str, Any] = {}
        if profile.max_output_tokens is not None:
            name = self.capabilities.max_output_tokens_parameter
            if name:
                parameters[name] = profile.max_output_tokens
        if self.capabilities.reasoning_toggle:
            value = (
                self.capabilities.reasoning_toggle_enabled_value
                if profile.reasoning_enabled
                else self.capabilities.reasoning_toggle_disabled_value
            )
            if value is not None:
                parameters[self.capabilities.reasoning_toggle] = value
        return parameters


class DiagnosedModel:
    """Forward model calls while detecting truncation and malformed Tool Calls."""

    def __init__(self, model: OpenAIServerModel, role: str):
        self.model = model
        self.role = role

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self.generate(*args, **kwargs)

    def generate(self, *args: Any, **kwargs: Any) -> Any:
        response = self.model.generate(*args, **kwargs)
        diagnostics = diagnose_response(response)
        if diagnostics.finish_reason in {"length", "max_output_tokens", "content_filter"}:
            raise ModelResponseError(
                "model_output",
                "The model response was truncated or stopped before complete output.",
                diagnostics,
            )
        if not diagnostics.content_present and not diagnostics.tool_call_count:
            raise ModelResponseError(
                "model_output",
                "The model returned neither usable content nor valid Tool Calls.",
                diagnostics,
            )
        tool_calls = getattr(response, "tool_calls", None) or []
        for tool_call in tool_calls:
            function = getattr(tool_call, "function", None)
            arguments = getattr(function, "arguments", None)
            if function is None or not getattr(function, "name", ""):
                raise ModelResponseError(
                    "invalid_tool_call",
                    "A Tool Call has no function name.",
                    diagnostics,
                )
            if not isinstance(arguments, str) or not arguments.strip():
                raise ModelResponseError(
                    "invalid_tool_call",
                    "A Tool Call has empty or missing arguments.",
                    diagnostics,
                )
            try:
                json.loads(arguments)
            except json.JSONDecodeError as exc:
                raise ModelResponseError(
                    "invalid_tool_call",
                    f"A Tool Call has invalid JSON arguments: {exc}",
                    diagnostics,
                ) from exc
        return response


class ModelResponseError(RuntimeError):
    def __init__(self, stage: str, message: str, diagnostics: ResponseDiagnostics):
        super().__init__(
            f"{message} diagnostics={json.dumps(diagnostics.safe_dict(), ensure_ascii=False)}"
        )
        self.stage = stage
        self.diagnostics = diagnostics


def diagnose_response(response: Any) -> ResponseDiagnostics:
    raw = getattr(response, "raw", None)
    choices = getattr(raw, "choices", None)
    choice = choices[0] if choices else None
    finish_reason = getattr(choice, "finish_reason", None)
    if finish_reason is None and isinstance(raw, dict):
        raw_choices = raw.get("choices", [])
        if raw_choices:
            finish_reason = raw_choices[0].get("finish_reason")
    usage = getattr(raw, "usage", None)
    if usage is None and isinstance(raw, dict):
        usage = raw.get("usage")

    def usage_value(name: str) -> int | None:
        if usage is None:
            return None
        if isinstance(usage, dict):
            value = usage.get(name)
        else:
            value = getattr(usage, name, None)
        return value if isinstance(value, int) else None

    content = getattr(response, "content", None)
    content_present = isinstance(content, str) and bool(content.strip())
    content_length = len(content) if isinstance(content, str) else 0

    reasoning_content_present = False
    reasoning_content_length = 0
    message = getattr(choice, "message", None)
    reasoning = getattr(message, "reasoning_content", None)
    if reasoning is None and isinstance(raw, dict):
        raw_choice = raw.get("choices", [{}])[0]
        raw_message = raw_choice.get("message", {})
        reasoning = raw_message.get("reasoning_content")
    if isinstance(reasoning, str):
        reasoning_content_present = bool(reasoning)
        reasoning_content_length = len(reasoning)

    tool_calls = getattr(response, "tool_calls", None) or []
    return ResponseDiagnostics(
        finish_reason=finish_reason,
        prompt_tokens=usage_value("prompt_tokens"),
        completion_tokens=usage_value("completion_tokens"),
        total_tokens=usage_value("total_tokens"),
        content_present=content_present,
        content_length=content_length,
        reasoning_content_present=reasoning_content_present,
        reasoning_content_length=reasoning_content_length,
        tool_call_count=len(tool_calls),
    )


class ModelFactory:
    def __init__(self, adapter: OpenAICompatibleAdapter | None = None):
        self.adapter = adapter or OpenAICompatibleAdapter()

    def create(
        self,
        role: str,
        *,
        model_id: str,
        api_base: str | None,
        api_key: str | None,
        timeout: int = 300,
    ) -> DiagnosedModel:
        if role == "reasoning":
            profile = ModelProfile(
                reasoning_enabled=_reasoning_enabled(),
                max_output_tokens=int(os.getenv("REASONING_MAX_OUTPUT_TOKENS", "8192")),
            )
        elif role == "execution":
            profile = ModelProfile(
                reasoning_enabled=_reasoning_enabled(),
                max_output_tokens=int(os.getenv("EXECUTION_MAX_OUTPUT_TOKENS", "8192")),
            )
        else:
            raise ValueError(f"Unknown model role: {role}")
        request_parameters = self.adapter.translate(profile)
        underlying = OpenAIServerModel(
            model_id=model_id,
            api_base=api_base,
            api_key=api_key,
            client_kwargs={"timeout": timeout, "max_retries": 0},
            **request_parameters,
        )
        return DiagnosedModel(underlying, role)
