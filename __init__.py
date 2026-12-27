"""Flatkey model provider for Hermes Agent.

Flatkey (https://flatkey.ai) is an AI infrastructure platform with one API key for AI models and
tools. This plugin registers its OpenAI-compatible Chat Completions endpoint,
https://router.flatkey.ai/v1, as the provider ``flatkey`` and nothing else: no tools, hooks,
middleware, commands, background work or telemetry.

What it adds over a plain custom endpoint:

* Reasoning levels per model. Hermes asks for "medium" when nothing is configured, and GLM 5.4
  answers HTTP 400 to that level. Every request uses a level the model takes, never a stronger one
  than you asked for unless the model has no weaker one.
* "Reasoning off" the way each model family is told about it. Models that always think get their
  lowest level instead of an error.
* Context windows and picture input per model.
* A model picker without the image and video models that the same key also opens.
* A used-up balance, or a key at its own credit limit, is reported as that and not as a wrong key.
"""

from __future__ import annotations

import re
from typing import Any, NamedTuple

from providers import register_provider
from providers.base import ProviderProfile

BASE_URL = "https://router.flatkey.ai/v1"
KEYS_URL = "https://console.flatkey.ai/sign-up?redirect=/keys&utm_source=hermes&utm_medium=plugin&utm_campaign=own_hermes"
DEFAULT_MODEL = "deepseek-v4-1-flash-1214"

# Hermes' levels, weakest first.
LADDER = ("minimal", "low", "medium", "high", "xhigh", "max", "ultra")

# How a model family is told not to think.
THINKING_DISABLED = {"thinking": {"type": "disabled"}}
ENABLE_THINKING_FALSE = {"enable_thinking": False}


class Model(NamedTuple):
    context: int
    vision: bool
    efforts: tuple[str, ...]  # reasoning_effort values the model takes; () = it has no levels
    off: dict[str, Any] | None  # request fields that switch thinking off; None = it always thinks


_DEEPSEEK = ("low", "medium", "high", "max")
_THREE = ("low", "high", "max")
_MINIMAX = ("low", "medium", "high", "xhigh", "max")

# Checked on the live endpoint on 2026-12-23: every row answered a request with a tool, at "medium"
# or at the level this table turns it into, and with its "off" fields where it has them.
MODELS: dict[str, Model] = {
    "deepseek-v4-1-flash-1214": Model(1_000_000, True, _DEEPSEEK, THINKING_DISABLED),
    "deepseek-v4-1-flash-1017": Model(1_000_000, True, _DEEPSEEK, THINKING_DISABLED),
    "deepseek-v4-1-flash": Model(1_000_000, True, _DEEPSEEK, THINKING_DISABLED),
    "deepseek-v4-flash": Model(1_000_000, False, _DEEPSEEK, THINKING_DISABLED),
    "deepseek-v4-pro": Model(1_000_000, False, _DEEPSEEK, THINKING_DISABLED),
    "deepseek-v4.1-1214-uncensored": Model(1_000_000, True, _DEEPSEEK, THINKING_DISABLED),
    "glm-5.4": Model(1_000_000, True, _THREE, None),
    "glm-5.3": Model(1_000_000, False, _THREE, None),
    "glm-5.3-flashx": Model(1_000_000, True, _THREE, None),
    "glm-5.2": Model(1_000_000, False, ("high", "max"), THINKING_DISABLED),
    "kimi-k3.1-pro": Model(1_048_576, True, _THREE, None),
    "kimi-k3": Model(1_048_576, True, _THREE, None),
    "qwen4-max": Model(1_000_000, True, ("low", "high", "xhigh"), ENABLE_THINKING_FALSE),
    "qwen3.8-max": Model(1_000_000, True, ("low", "medium", "xhigh"), ENABLE_THINKING_FALSE),
    "qwen3.8-flash": Model(1_000_000, True, ("low", "medium", "xhigh"), ENABLE_THINKING_FALSE),
    "qwen3.7-flash": Model(1_000_000, True, (), ENABLE_THINKING_FALSE),
    "MiniMax-M4": Model(1_000_000, True, _MINIMAX, None),
    "MiniMax-M3.1-Flash": Model(1_000_000, True, _MINIMAX, None),
}
_BY_LOWER_ID = {model_id.lower(): model for model_id, model in MODELS.items()}

# What a used-up balance or key limit is called in an error's "code".
_QUOTA_CODES = {"insufficient_user_quota", "pre_consume_token_quota_failed"}

# The same key also opens image, video and music models; Hermes cannot chat with those.
_MEDIA_ID = re.compile(
    r"image|video|banana|seedream|seedance|kling|happywan|wan\d|minimax-h\d|magi-|sonilo", re.IGNORECASE
)


def lookup(model: str | None) -> Model | None:
    return _BY_LOWER_ID.get(str(model or "").strip().lower())


def nearest_effort(wanted: str, efforts: tuple[str, ...]) -> str | None:
    """*wanted*, or the next weaker level in *efforts*, or its weakest; None for an unknown word."""
    if wanted not in LADDER or not efforts:
        return None
    limit = LADDER.index(wanted)
    weaker = [level for level in efforts if LADDER.index(level) <= limit]
    return weaker[-1] if weaker else efforts[0]


class FlatkeyProfile(ProviderProfile):
    """Chat Completions on router.flatkey.ai."""

    def default_reasoning_config(self, model: str | None = None) -> dict | None:
        return {"enabled": True, "effort": "medium"}

    def supported_reasoning_efforts(self, model: str | None) -> tuple[str, ...] | None:
        known = lookup(model)
        return known.efforts if known else None

    def get_model_context_length(self, model: str) -> int | None:
        known = lookup(model)
        return known.context if known else None

    def build_api_kwargs_extras(
        self, *, reasoning_config: dict | None = None, model: str | None = None, **context: Any
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        if not isinstance(reasoning_config, dict):
            return {}, {}
        wanted = str(reasoning_config.get("effort") or "").strip().lower()
        off = reasoning_config.get("enabled") is False or wanted in {"none", "false", "disabled"}
        known = lookup(model)
        if known is None:  # another model from the live list: the common OpenAI-style wording
            level = "none" if off else nearest_effort(wanted, LADDER[:-1])
            return {}, ({"reasoning_effort": level} if level else {})
        if off:
            if known.off is not None:
                return dict(known.off), {}
            return {}, {"reasoning_effort": known.efforts[0]}
        level = nearest_effort(wanted, known.efforts)
        return {}, ({"reasoning_effort": level} if level else {})

    def fetch_models(
        self, *, api_key: str | None = None, base_url: str | None = None, timeout: float = 8.0
    ) -> list[str] | None:
        ids = super().fetch_models(api_key=api_key, base_url=base_url, timeout=timeout)
        if ids is None:
            return None
        return [model_id for model_id in ids if not _MEDIA_ID.search(model_id)]


def explain_error(
    error: Any, *, status_code: int | None = None, error_code: str | None = None, message: str = "", **context: Any
) -> dict[str, Any] | None:
    """A key at its own credit limit arrives as HTTP 403; without this Hermes would call the key wrong."""
    text = str(message).lower()
    if status_code == 403 and (error_code in _QUOTA_CODES or "user quota" in text or "token quota" in text):
        return {"reason": "billing", "retryable": False, "should_rotate_credential": True, "should_fallback": True}
    return None


register_provider(
    FlatkeyProfile(
        name="flatkey",
        aliases=("flatkey-ai",),
        display_name="Flatkey",
        description="Flatkey (one key for DeepSeek, GLM, Kimi, Qwen, MiniMax and more)",
        signup_url=KEYS_URL,
        env_vars=("FLATKEY_API_KEY", "FLATKEY_BASE_URL"),
        base_url=BASE_URL,
        classify_api_error=explain_error,
        fallback_models=tuple(MODELS),
        default_aux_model=DEFAULT_MODEL,
        model_capabilities={
            model_id: {
                "supports_reasoning": True,
                "supports_vision": model.vision,
                "supports_tools": True,
                "context_window": model.context,
            }
            for model_id, model in MODELS.items()
        },
    )
)
