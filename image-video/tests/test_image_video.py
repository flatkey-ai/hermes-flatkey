"""Offline tests. Hermes' own modules are stubbed, so Hermes is not needed."""

from __future__ import annotations

import importlib.util
import io
import sys
import types
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parent.parent / "__init__.py"


def load():
    stubs = {name: types.ModuleType(name) for name in (
        "agent", "agent.image_gen_provider", "agent.video_gen_provider", "agent.secret_scope")}
    image, video = stubs["agent.image_gen_provider"], stubs["agent.video_gen_provider"]
    image.ImageGenProvider = video.VideoGenProvider = object
    image.DEFAULT_ASPECT_RATIO, video.DEFAULT_RESOLUTION = "landscape", "720p"
    image.resolve_aspect_ratio = lambda value: value
    image.normalize_reference_images = lambda value: value
    for module in (image, video):
        module.error_response = lambda **fields: {"success": False, **fields}
        module.success_response = lambda **fields: {"success": True, **fields}
    image.save_url_image = lambda link, **_: "/saved.png"
    video.save_url_video = mock.Mock(return_value="/saved.mp4")
    stubs["agent.secret_scope"].get_secret = lambda name, default=None: {"FLATKEY_API_KEY": "sk-test"}.get(name, default)
    stubs["agent"].image_gen_provider, stubs["agent"].video_gen_provider = image, video
    spec = importlib.util.spec_from_file_location("flatkey_image_video", PLUGIN)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, {**stubs, "flatkey_image_video": module}):
        spec.loader.exec_module(module)
    return module


class ImageVideo(unittest.TestCase):
    def setUp(self):
        self.m = load()
        self.m.time = mock.Mock(monotonic=mock.Mock(return_value=0.0))

    def body(self, model, **changes):
        fields = dict(seconds=5, resolution="720p", ratio=None, audio=None, first=None, last=None, references=[], seed=None)
        return self.m.video_request(model, "x", **{**fields, **changes})

    def test_version_matches_the_manifest(self):
        self.assertIn(f'version: "{self.m.VERSION}"', PLUGIN.with_name("plugin.yaml").read_text())

    def test_every_image_model_has_a_request(self):
        for model in self.m.IMAGE_MODELS:
            for sources in ([], ["https://a/b.jpg"]):
                path, body = self.m.image_request(model, "x", "square", sources)
                self.assertTrue(path.startswith(("/v1/images/", f"/v1beta/models/{model}:")), path)
                self.assertEqual("https://a/b.jpg" in str(body), bool(sources), model)

    def test_a_local_picture_goes_inline_to_gemini(self):
        _, body = self.m.image_request("gemini-nano-banana-3", "x", "square", ["data:image/webp;base64,QQ=="])
        self.assertEqual(body["contents"][0]["parts"][1], {"inlineData": {"mimeType": "image/webp", "data": "QQ=="}})

    def test_a_jpeg_is_saved_as_one(self):
        self.m.images.save_b64_image = mock.Mock(return_value="/saved")
        for data, extension in (("/9j/4AAQ", "jpg"), ("iVBORw0K", "png")):
            with mock.patch.object(self.m, "call", return_value={"data": [{"b64_json": data}]}):
                self.assertTrue(self.m.FlatkeyImages().generate("x", "square")["success"])
            self.assertEqual(self.m.images.save_b64_image.call_args.kwargs["extension"], extension)

    def test_every_video_model_takes_the_defaults(self):
        for model, known in self.m.VIDEO_MODELS.items():
            self.assertIn(self.body(model)["resolution"], known.resolutions, model)
            self.assertIn(known.resolution, known.resolutions, model)

    def test_kling_gets_only_its_own_fields(self):
        body = self.body("kling-4.0", first="https://a", last="https://b", audio=True)
        self.assertEqual(set(body), {"model", "prompt", "duration", "resolution", "image", "metadata"})

    def test_seedance_25_follows_its_first_frame(self):
        self.assertEqual(self.body("seedance-2.5", first="https://a", ratio="9:16")["ratio"], "adaptive")

    def test_what_a_model_cannot_do_is_refused(self):
        for model, changes in (
            ("kling-4.0", {"references": ["https://a"]}), ("kling-4.0", {"ratio": "9:16"}), ("kling-4.0", {"seconds": 31}),
            ("seedance-2.0-mini", {"resolution": "4k"}), ("kling-4.0-flash", {"resolution": "1080p"}), ("seedance-2.0", {"last": "https://a"}),
            ("seedance-2.0", {"first": "https://a", "references": ["https://b"]}),
            ("grok-imagine-video", {"first": "https://a", "last": "https://b"}),
        ):
            with self.assertRaises(self.m.FlatkeyError, msg=f"{model} {changes}"):
                self.body(model, **changes)

    def test_a_paid_request_is_sent_once(self):
        with mock.patch.object(self.m, "call", side_effect=TimeoutError("slow")) as call:
            answer = self.m.FlatkeyVideos().generate("x")
        self.assertEqual(call.call_count, 1)
        self.assertIn("before trying again", answer["error"])

    def test_a_failed_look_is_repeated(self):
        busy = urllib.error.HTTPError("u", 503, "busy", {}, io.BytesIO(b""))
        answers = [{"id": "t", "status": "queued"}, busy, OSError("offline"), {"status": "completed", "metadata": {"url": "https://cdn.test/v.mp4"}}]
        with mock.patch.object(self.m, "call", side_effect=answers):
            self.assertEqual(self.m.FlatkeyVideos().generate("x")["video"], "/saved.mp4")

    def test_a_failed_clip_says_why(self):
        with mock.patch.object(self.m, "call", return_value={"id": "t", "status": "failed", "error": {"message": "refused"}}):
            self.assertIn("refused", self.m.FlatkeyVideos().generate("x")["error"])

    def test_the_key_goes_to_flatkey_only(self):
        for link, sent in (("https://router.flatkey.ai/v1/videos/t/content", True), ("https://cdn.test/v.mp4", False)):
            self.m.FlatkeyVideos._download("sk-test", link)
            self.assertEqual("Authorization" in self.m.videos.save_url_video.call_args.kwargs["headers"], sent)


if __name__ == "__main__":
    unittest.main()
