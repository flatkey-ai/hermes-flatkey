"""Offline tests for the Flatkey provider plugin. ``providers`` is stubbed, so Hermes is not needed."""

from __future__ import annotations

import importlib.util
import sys
import types
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parent.parent / "__init__.py"
LIVE_IDS = ["deepseek-v4-1-flash-1214", "glm-5.4", "gemini-4-neon"]
MEDIA_IDS = [
    "gpt-image-2.6-flare", "gemini-nano-banana-3", "gemini-3-pro-image", "seedream-5-0", "seedance-2.5",
    "kling-4.0", "happywan-prime", "wan3.0-video", "MiniMax-H3", "minimax-h3-uncensored", "magi-2",
    "grok-imagine-video", "sonilo-video-to-music",
]


class StubProfile:
    live: list[str] | None = LIVE_IDS + MEDIA_IDS

    def __init__(self, **fields):
        self.__dict__.update(fields)

    def fetch_models(self, *, api_key=None, base_url=None, timeout=8.0):
        return self.live


def load():
    registered = []
    providers = types.ModuleType("providers")
    providers.register_provider = registered.append
    base = types.ModuleType("providers.base")
    base.ProviderProfile = StubProfile
    spec = importlib.util.spec_from_file_location("flatkey_plugin", PLUGIN)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, {"providers": providers, "providers.base": base, "flatkey_plugin": module}):
        spec.loader.exec_module(module)
    return module, registered


class FlatkeyPlugin(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module, cls.registered = load()
        cls.profile = cls.registered[0]

    def sent(self, model, config):
        return self.profile.build_api_kwargs_extras(reasoning_config=config, model=model)

    def test_registers_one_provider(self):
        self.assertEqual([p.name for p in self.registered], ["flatkey"])
        self.assertEqual(self.profile.base_url, "https://router.flatkey.ai/v1")
        self.assertEqual(self.profile.env_vars, ("FLATKEY_API_KEY", "FLATKEY_BASE_URL"))
        self.assertIn(self.profile.default_aux_model, self.profile.fallback_models)
        self.assertEqual(set(self.profile.model_capabilities), set(self.module.MODELS))

    def test_the_first_rows_are_different_makers(self):
        shown = self.profile.fallback_models
        self.assertEqual(shown[0], self.module.DEFAULT_MODEL)
        self.assertEqual([m.split("-")[0] for m in shown[:5]], ["deepseek", "deepseek", "claude", "gpt", "gemini"])
        self.assertIn("uncensored", shown[1])
        self.assertEqual(len(shown), len(set(shown)))
        self.assertLessEqual(set(self.module.MODELS), set(shown))
        self.assertFalse([m for m in shown if self.module._MEDIA_ID.search(m)])

    def test_every_level_is_one_the_model_takes(self):
        for model_id, model in self.module.MODELS.items():
            for wanted in self.module.LADDER:
                body, top = self.sent(model_id, {"enabled": True, "effort": wanted})
                self.assertEqual(body, {}, model_id)
                if model.efforts:
                    self.assertIn(top["reasoning_effort"], model.efforts, model_id)
                else:
                    self.assertEqual(top, {}, model_id)

    def test_default_level_is_never_rejected_by_glm(self):
        default = self.profile.default_reasoning_config("glm-5.4")
        self.assertEqual(self.sent("glm-5.4", default), ({}, {"reasoning_effort": "low"}))

    def test_a_level_is_never_raised_when_a_weaker_one_exists(self):
        self.assertEqual(self.sent("kimi-k3", {"effort": "xhigh"})[1], {"reasoning_effort": "high"})
        self.assertEqual(self.sent("qwen3.8-max", {"effort": "max"})[1], {"reasoning_effort": "xhigh"})
        self.assertEqual(self.sent("glm-5.2", {"effort": "low"})[1], {"reasoning_effort": "high"})

    def test_reasoning_off(self):
        for config in ({"enabled": False}, {"enabled": True, "effort": "none"}):
            self.assertEqual(self.sent("deepseek-v4-pro", config), ({"thinking": {"type": "disabled"}}, {}))
            self.assertEqual(self.sent("qwen4-max", config), ({"enable_thinking": False}, {}))
            self.assertEqual(self.sent("MiniMax-M4", config), ({}, {"reasoning_effort": "low"}))
            self.assertEqual(self.sent("gemini-4-neon", config), ({}, {"reasoning_effort": "none"}))

    def test_the_off_fields_are_a_copy(self):
        self.sent("qwen4-max", {"enabled": False})[0]["enable_thinking"] = True
        self.assertEqual(self.sent("qwen4-max", {"enabled": False})[0], {"enable_thinking": False})

    def test_no_reasoning_config_sends_nothing(self):
        self.assertEqual(self.sent("glm-5.4", None), ({}, {}))

    def test_context_window_per_model(self):
        self.assertEqual(self.profile.get_model_context_length("glm-5.4"), 1_000_000)
        self.assertEqual(self.profile.get_model_context_length("kimi-k3"), 1_048_576)
        self.assertIsNone(self.profile.get_model_context_length("gemini-4-neon"))

    def test_picker_has_chat_models_only(self):
        self.assertEqual(self.profile.fetch_models(api_key="k"), LIVE_IDS)
        with mock.patch.object(StubProfile, "live", None):
            self.assertIsNone(self.profile.fetch_models(api_key="k"))

    def test_a_used_up_limit_is_not_called_a_wrong_key(self):
        explain = self.profile.classify_api_error
        for code, message in (
            ("insufficient_user_quota", ""),
            ("pre_consume_token_quota_failed", ""),
            ("", "Insufficient user quota"),
            ("", "API token quota is insufficient: current balance $0.01"),
        ):
            self.assertEqual(explain(None, status_code=403, error_code=code, message=message)["reason"], "billing")
        self.assertIsNone(explain(None, status_code=403, error_code="", message="Forbidden"))
        self.assertIsNone(explain(None, status_code=401, error_code="", message="Invalid token"))

    def test_version_matches_the_manifest(self):
        self.assertIn(f'version: "{self.module.VERSION}"', (PLUGIN.parent / "plugin.yaml").read_text())

    def test_sign_in_start(self):
        answer = {
            "device_code": "secret", "user_code": "ABCD-1234", "verification_uri": "https://console.flatkey.ai/cli/authorize",
            "verification_uri_complete": "https://console.flatkey.ai/cli/authorize?user_code=ABCD-1234",
            "expires_in": 600, "interval": 5,
        }
        with mock.patch.object(self.module, "_post", return_value=answer) as post:
            login = self.profile.start_device_login()
        self.assertEqual(set(post.call_args.args[1]), {"client_name", "client_version", "device_id"})
        self.assertEqual(login["user_code"], "ABCD-1234")
        self.assertTrue(login["verification_url"].endswith("user_code=ABCD-1234"))
        self.assertEqual(login["state"], {"device_code": "secret"})

    def test_sign_in_poll(self):
        def poll(**answer):
            with mock.patch.object(self.module, "_post", **answer):
                return self.profile.poll_device_login({"device_code": "secret"})

        def http(code):
            return urllib.error.HTTPError("https://console.flatkey.ai", code, "", {}, None)

        self.assertEqual(
            poll(return_value={"status": "approved", "api_key": "sk-1"}), {"status": "approved", "credential": "sk-1"}
        )
        self.assertEqual(poll(return_value={"status": "approved"})["status"], "error")
        for status in ("pending", "denied", "expired"):
            self.assertEqual(poll(return_value={"status": status})["status"], status)
        self.assertEqual(poll(side_effect=http(429))["status"], "pending")
        self.assertEqual(poll(side_effect=http(502))["status"], "pending")
        self.assertEqual(poll(side_effect=http(403))["status"], "error")
        self.assertEqual(poll(side_effect=urllib.error.URLError("offline"))["status"], "pending")
        self.assertEqual(poll(side_effect=self.module.SignInError("Invalid device code"))["message"], "Invalid device code")

    def test_a_key_on_the_command_line_stays_with_hermes(self):
        args = types.SimpleNamespace(api_key="sk-1", auth_type=None)
        with mock.patch.object(self.module, "_post") as post:
            self.assertFalse(self.profile.auth_handler("add", args))
            self.assertFalse(self.profile.auth_handler("status", types.SimpleNamespace()))
        post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
