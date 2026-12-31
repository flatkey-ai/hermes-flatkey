"""Flatkey as an image and a video backend for Hermes Agent.

Registers the image provider and the video provider ``flatkey``, so that Flatkey's models can be
chosen under ``hermes tools`` > Image Generation and Video Generation. Nothing else: no tools,
hooks, commands, background work or telemetry.

Every order is paid, so a request that makes something is sent once and never repeated, and an
option a model does not have is refused before anything is ordered.
"""

from __future__ import annotations

import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, NamedTuple

from agent import image_gen_provider as images
from agent import video_gen_provider as videos
from agent.secret_scope import get_secret

logger = logging.getLogger(__name__)

VERSION = "1.0.1"
BASE_URL = "https://router.flatkey.ai/v1"
KEYS_URL = "https://console.flatkey.ai/sign-up?redirect=/keys&utm_source=hermes&utm_medium=plugin&utm_campaign=own_hermesmedia"
TASKS_URL = "https://console.flatkey.ai/usage-logs/task"
IMAGE_TIMEOUT = 300.0
POLL_SECONDS = 5.0
VIDEO_TIMEOUT = 1200.0
DEFAULT_SECONDS = 5
MAX_IMAGE_REFERENCES = 5

GEMINI, GPT, SEEDREAM, GROK = "gemini", "gpt", "seedream", "grok"

# Best first; the first row is the default.
IMAGE_MODELS: dict[str, tuple[str, str, str]] = {  # id: (family, name, what it is good for)
    "gemini-nano-banana-3": (GEMINI, "Nano Banana 3", "First choice, also for changing a picture"),
    "gpt-image-2.6-flare": (GPT, "GPT Image 2.6 Flare", "Follows a prompt closely, words in pictures"),
    "gpt-image-2.6-sunburst": (GPT, "GPT Image 2.6 Sunburst", "GPT Image 2.6, the other variant"),
    "seedream-5-0-pro": (SEEDREAM, "Seedream 5.0 Pro", "Hard prompts, high resolution"),
    "seedream-5-0": (SEEDREAM, "Seedream 5.0", "High resolution, price per picture"),
    "seedream-5-0-flash": (SEEDREAM, "Seedream 5.0 Flash", "Lowest price per picture"),
    "grok-imagine-image-2.0": (GROK, "Grok Imagine Image 2.0", "xAI's image model"),
    "gpt-image-2.5-flare": (GPT, "GPT Image 2.5 Flare", "Earlier GPT Image"),
    "gpt-image-2.5-sunburst": (GPT, "GPT Image 2.5 Sunburst", "Earlier GPT Image"),
    "gpt-image-2": (GPT, "GPT Image 2", "Earlier GPT Image"),
    "gemini-3-pro-image": (GEMINI, "Nano Banana Pro", "Gemini 3 Pro Image"),
    "gemini-3.1-flash-image": (GEMINI, "Nano Banana 2", "Gemini 3.1 Flash Image"),
    "gemini-3.1-flash-lite-image": (GEMINI, "Nano Banana 2 Lite", "Gemini 3.1 Flash Lite Image"),
    "gemini-2.5-flash-image": (GEMINI, "Nano Banana", "Gemini 2.5 Flash Image"),
    "seedream-4-5": (SEEDREAM, "Seedream 4.5", "Earlier Seedream"),
}
_RATIOS = {"square": "1:1", "landscape": "16:9", "portrait": "9:16"}
_GPT_SIZES = {"square": "1024x1024", "landscape": "1536x1024", "portrait": "1024x1536"}
_SEEDREAM_SIZES = {"square": "2048x2048", "landscape": "2560x1440", "portrait": "1440x2560"}

CONTENT, KLING, GROK_VIDEO = "content", "kling", "grok_video"


class Video(NamedTuple):
    name: str
    strengths: str
    shape: str  # how the request names its options
    resolutions: tuple[str, ...]
    resolution: str  # used when the caller names none
    seconds: tuple[int, int]
    references: int  # most reference pictures


_HD = ("480p", "720p", "1080p")
_SD = ("480p", "720p")
_UNCENSORED = ("540P", "768P", "1080P")
VIDEO_MODELS: dict[str, Video] = {
    "seedance-2.0-mini": Video("Seedance 2.0 Mini", "Drafts at a low price", CONTENT, _SD, "720p", (4, 15), 9),
    "seedance-2.5": Video("Seedance 2.5", "Newest Seedance, longer clips", CONTENT, _HD, "720p", (4, 30), 30),
    "seedance-2.5-flash": Video("Seedance 2.5 Flash", "Seedance 2.5 for less", CONTENT, _SD, "720p", (4, 30), 30),
    "kling-4.0": Video("Kling 4.0", "Another look for a hard shot", KLING, ("720p", "1080p"), "720p", (3, 30), 0),
    "wan3.0-video": Video("Wan 3.0", "Shots with reference pictures", CONTENT, _HD, "720p", (2, 30), 10),
    "minimax-h3-uncensored": Video("MiniMax H3 Uncensored", "Fewer refusals", CONTENT, _UNCENSORED, "768P", (2, 15), 9),
    "minimax-h3-max-uncensored": Video("MiniMax H3 Max Uncensored", "Fewer refusals, larger model", CONTENT, _UNCENSORED, "768P", (5, 15), 9),
    "MiniMax-H3": Video("MiniMax H3", "Clips in 2K", CONTENT, ("768P", "2K"), "768P", (4, 15), 9),
    "seedance-2.0": Video("Seedance 2.0", "Final clips up to 4K", CONTENT, (*_HD, "4k"), "720p", (4, 15), 9),
    "seedance-2.0-fast": Video("Seedance 2.0 Fast", "Quicker Seedance 2.0", CONTENT, _SD, "720p", (4, 15), 9),
    "kling-4.0-flash": Video("Kling 4.0 Flash", "Kling 4.0 for less", KLING, ("720p", "1080p"), "720p", (3, 30), 0),
    "kling-4.5-preview": Video("Kling 4.5 Preview", "Early look at Kling 4.5", KLING, ("480p", "1080p"), "1080p", (3, 45), 0),
    "wan3.0-video-prime": Video("Wan 3.0 Prime", "Wan 3.0, higher tier", CONTENT, _HD, "720p", (2, 30), 10),
    "happywan": Video("HappyWan", "Clips of up to 45 seconds", CONTENT, _HD, "720p", (2, 45), 50),
    "happywan-prime": Video("HappyWan Prime", "HappyWan, higher tier", CONTENT, _HD, "720p", (2, 45), 50),
    "magi-2": Video("Magi 2", "1080p only", CONTENT, ("1080p",), "1080p", (4, 30), 10),
    "grok-imagine-video-1.5": Video("Grok Imagine Video 1.5", "xAI's video model", GROK_VIDEO, _HD, "720p", (1, 15), 14),
    "grok-imagine-video": Video("Grok Imagine Video", "Earlier Grok video", GROK_VIDEO, _SD, "720p", (1, 15), 7),
}
_VIDEO_RATIOS = ("16:9", "9:16", "1:1", "4:3", "3:4", "21:9")

SETUP = {
    "badge": "paid",
    "env_vars": [{"key": "FLATKEY_API_KEY", "prompt": "Flatkey API key", "url": KEYS_URL}],
}


class FlatkeyError(Exception):
    def __init__(self, message: str, kind: str = "api_error"):
        super().__init__(message)
        self.kind = kind


# ---- the connection ----


def api_key() -> str:
    """FLATKEY_API_KEY, or the key that "Sign in with Flatkey" keeps in Hermes' credential pool."""
    key = (get_secret("FLATKEY_API_KEY", "") or "").strip()
    if key:
        return key
    try:
        from agent.credential_pool import load_pool

        entry = load_pool("flatkey").peek()
        return (entry.runtime_api_key or "").strip() if entry else ""
    except Exception as error:
        logger.debug("no Flatkey sign-in found: %s", error)
        return ""


def base_url() -> str:
    return ((get_secret("FLATKEY_BASE_URL", "") or "").strip() or BASE_URL).rstrip("/")


def _error_text(raw: bytes, status: int) -> str:
    try:
        answer = json.loads(raw)
        error = answer.get("error")
        text = error.get("message") if isinstance(error, dict) else error
        text = text or answer.get("message")
    except (ValueError, AttributeError):
        text = None
    return str(text or f"Flatkey answered HTTP {status}.")


def call(key: str, url: str, body: dict[str, Any] | None = None, timeout: float = 60.0) -> dict[str, Any]:
    """One request. Raises HTTPError with ``.message``, or OSError when no answer came."""
    headers = {
        "Authorization": f"Bearer {key}",
        "Accept": "application/json",
        # Flatkey's firewall refuses urllib's own User-Agent.
        "User-Agent": f"hermes-flatkey-image-video/{VERSION}",
    }
    if "/v1beta/" in url:
        headers["x-goog-api-key"] = key
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        answer = json.loads(response.read())
    if not isinstance(answer, dict):
        raise ValueError("not an object")
    return answer


def order(key: str, url: str, body: dict[str, Any], timeout: float) -> dict[str, Any]:
    """Send a paid request once. When no answer comes, it may still have been carried out."""
    try:
        return call(key, url, body, timeout)
    except urllib.error.HTTPError as error:
        message = _error_text(error.read(), error.code)
        raise FlatkeyError(message, "auth_required" if error.code == 401 else "api_error") from None
    except (OSError, ValueError) as error:
        raise FlatkeyError(
            f"No usable answer from Flatkey ({error}). The order may have arrived and been paid: look at "
            f"{TASKS_URL} before trying again.",
            "timeout" if isinstance(error, TimeoutError) else "connection_error",
        ) from None


def result_of(answer: dict[str, Any]) -> tuple[str | None, str | None]:
    """``(link, base64)`` of the first picture or clip in any of the shapes Flatkey answers with."""
    items: list[Any] = []
    for name in ("data", "artifacts", "content"):
        if isinstance(answer.get(name), list):
            items += answer[name]
    for candidate in answer.get("candidates") or []:
        items += (candidate.get("content") or {}).get("parts") or []
    items += [answer.get("metadata"), answer.get("video"), answer]
    for item in items:
        if not isinstance(item, dict):
            continue
        for name in ("url", "video_url", "image_url", "temp_url"):
            value = item.get(name)
            link = value.get("url") if isinstance(value, dict) else value
            if isinstance(link, str) and link.startswith(("http://", "https://")):
                return link, None
            if isinstance(link, str) and link.startswith("data:") and ";base64," in link:
                return None, link.split(";base64,", 1)[1]
        file = item.get("fileData") or item.get("file_data") or {}
        if file.get("fileUri") or file.get("file_uri"):
            return file.get("fileUri") or file.get("file_uri"), None
        inline = item.get("inlineData") or item.get("inline_data") or {}
        if item.get("b64_json") or inline.get("data"):
            return None, item.get("b64_json") or inline["data"]
    return None, None


def configured_model(section: str) -> str:
    try:
        from hermes_cli.config import load_config

        chosen = (load_config().get(section) or {}).get("model")
        return chosen.strip() if isinstance(chosen, str) else ""
    except Exception as error:
        logger.debug("could not read %s.model: %s", section, error)
        return ""


def pick(wanted: str | None, section: str, known: dict[str, Any]) -> str:
    """The named model, the one in the settings, or the default. The setting is shared by all
    providers, so it can still hold another provider's model."""
    for name in (wanted, configured_model(section)):
        if name and name.strip() in known:
            return name.strip()
    return next(iter(known))


_live: dict[str, tuple[float, frozenset[str]]] = {}


def usable(known: dict[str, Any]) -> list[str]:
    """The models of *known* that the key can use; all of them when the list cannot be read."""
    key = api_key()
    if not key:
        return list(known)
    url = f"{base_url()}/models"
    cached = _live.get(url)
    if cached is None or time.monotonic() - cached[0] > 300:
        try:
            answer = call(key, url, timeout=8.0)
            ids = frozenset(str(item.get("id")) for item in answer.get("data") or [] if isinstance(item, dict))
        except (OSError, ValueError) as error:
            logger.debug("Flatkey's model list could not be read: %s", error)
            return list(known)
        cached = _live[url] = (time.monotonic(), ids)
    return [name for name in known if name in cached[1]] or list(known)


# ---- pictures ----


def image_request(model: str, prompt: str, aspect: str, sources: list[str]) -> tuple[str, dict[str, Any]]:
    """``(path, body)``. The path starts at the host, because Gemini models have a route of their own."""
    family = IMAGE_MODELS[model][0]
    if family == GEMINI:
        parts: list[dict[str, Any]] = [{"text": prompt}]
        for source in sources:
            if source.startswith("data:"):
                header, _, data = source[5:].partition(";base64,")
                parts.append({"inlineData": {"mimeType": header or "image/png", "data": data}})
            else:
                path = urllib.parse.urlsplit(source).path.lower()
                kind = next((k for end, k in ((".jpg", "jpeg"), (".jpeg", "jpeg"), (".webp", "webp"), (".gif", "gif")) if path.endswith(end)), "png")
                parts.append({"fileData": {"mimeType": f"image/{kind}", "fileUri": source}})
        body: dict[str, Any] = {"contents": [{"role": "user", "parts": parts}], "temp_url": True}
        if not sources:  # a changed picture keeps its own shape
            body["generationConfig"] = {
                "responseModalities": ["TEXT", "IMAGE"], "imageConfig": {"aspectRatio": _RATIOS[aspect]},
            }
        return f"/v1beta/models/{model}:generateContent", body
    body = {"model": model, "prompt": prompt, "response_format": "url"}
    if family == SEEDREAM:
        body.update(size=_SEEDREAM_SIZES[aspect], watermark=False)
        if sources:  # Seedream takes references on the same route
            body["image"] = sources[0] if len(sources) == 1 else sources
        return "/v1/images/generations", body
    if family == GPT:
        body.update(size=_GPT_SIZES[aspect], temp_url=True)
        if sources:
            body["images"] = [{"image_url": source} for source in sources]
    else:
        body["aspect_ratio"] = _RATIOS[aspect]
        if sources:
            body["images"] = sources
    return ("/v1/images/edits" if sources else "/v1/images/generations"), body


class FlatkeyImages(images.ImageGenProvider):
    name = "flatkey"
    display_name = "Flatkey"

    def is_available(self) -> bool:
        return bool(api_key())

    def list_models(self) -> list[dict[str, Any]]:
        return [
            {"id": model, "display": IMAGE_MODELS[model][1], "speed": "", "strengths": IMAGE_MODELS[model][2], "price": ""}
            for model in usable(IMAGE_MODELS)
        ]

    def default_model(self) -> str:
        return next(iter(IMAGE_MODELS))

    def get_setup_schema(self) -> dict[str, Any]:
        return {"name": "Flatkey", "tag": "GPT Image, Nano Banana, Seedream and Grok with one key", **SETUP}

    def capabilities(self) -> dict[str, Any]:
        return {"modalities": ["text", "image"], "max_reference_images": MAX_IMAGE_REFERENCES}

    def generate(self, prompt: str, aspect_ratio: str = images.DEFAULT_ASPECT_RATIO, *, image_url: str | None = None,
                 reference_image_urls: list[str] | None = None, model: str | None = None, **kwargs: Any) -> dict[str, Any]:
        prompt = (prompt or "").strip()
        aspect = images.resolve_aspect_ratio(aspect_ratio)
        model = pick(model, "image_gen", IMAGE_MODELS)
        sources = ([image_url] if image_url else []) + (images.normalize_reference_images(reference_image_urls) or [])

        def fail(message: str, kind: str) -> dict[str, Any]:
            return images.error_response(
                error=message, error_type=kind, provider=self.name, model=model, prompt=prompt, aspect_ratio=aspect)

        key = api_key()
        if not prompt:
            return fail("A prompt is required.", "invalid_argument")
        if not key:
            return fail(f"No Flatkey key. Sign in with `hermes auth add flatkey`, or set FLATKEY_API_KEY from {KEYS_URL}", "auth_required")
        if len(sources) > MAX_IMAGE_REFERENCES:
            return fail(f"At most {MAX_IMAGE_REFERENCES} pictures can go in; got {len(sources)}. Nothing was ordered.", "invalid_argument")
        path, body = image_request(model, prompt, aspect, sources)
        try:
            answer = order(key, base_url().removesuffix("/v1") + path, body, IMAGE_TIMEOUT)
        except FlatkeyError as error:
            return fail(str(error), error.kind)
        link, data = result_of(answer)
        if not link and not data:
            return fail("The model returned no picture. It may have refused the request.", "empty_response")
        try:
            # Gemini answers with JPEG, the others with PNG; the first characters tell which.
            extension = {"/9j/": "jpg", "UklG": "webp"}.get((data or "")[:4], "png")
            saved = str(images.save_b64_image(data, prefix="flatkey", extension=extension) if data else images.save_url_image(link, prefix="flatkey"))
        except Exception as error:
            if not link:
                return fail(f"The picture was made but could not be saved: {error}", "io_error")
            logger.warning("Flatkey picture could not be saved (%s); returning its temporary link", error)
            saved = link
        return images.success_response(
            image=saved, model=model, prompt=prompt, aspect_ratio=aspect, provider=self.name,
            modality="image" if sources else "text")


# ---- videos ----


def video_request(model: str, prompt: str, *, seconds: int, resolution: str, ratio: str | None, audio: bool | None,
                  first: str | None, last: str | None, references: list[str], seed: int | None) -> dict[str, Any]:
    """The body of POST /v1/videos, or a FlatkeyError for something the model does not take."""
    known = VIDEO_MODELS[model]
    low, high = known.seconds
    if not low <= seconds <= high:
        raise FlatkeyError(f"{model} makes clips of {low} to {high} seconds, not {seconds}.", "invalid_argument")
    chosen = next((value for value in known.resolutions if value.lower() == resolution.lower()), None)
    if chosen is None:
        # Hermes fills in 720p when nobody named a resolution.
        if resolution.lower() != videos.DEFAULT_RESOLUTION:
            raise FlatkeyError(f"{model} makes {', '.join(known.resolutions)}, not {resolution}.", "invalid_argument")
        chosen = known.resolution
    if len(references) > known.references:
        raise FlatkeyError(f"{model} takes {known.references or 'no'} reference pictures; got {len(references)}.", "invalid_argument")
    if last and not first:
        raise FlatkeyError("A last frame needs a first frame too.", "invalid_argument")
    if references and first:
        raise FlatkeyError("Pass a first frame or reference pictures, not both.", "invalid_argument")
    body: dict[str, Any] = {"model": model, "prompt": prompt, "duration": seconds, "resolution": chosen}
    if known.shape == KLING:  # refuses every field it does not use; its shape follows the first frame
        if ratio and ratio != "16:9":
            raise FlatkeyError(f"{model} takes no aspect ratio; the shape follows the first frame.", "invalid_argument")
        if first:
            body["image"] = first
        if last:
            body["metadata"] = {"image_tail": last}
        return body
    if known.shape == GROK_VIDEO:
        if last:
            raise FlatkeyError(f"{model} takes no last frame.", "invalid_argument")
        if ratio:
            body["aspect_ratio"] = ratio
        if audio is not None:
            body["generate_audio"] = audio
        if first:
            body["image"] = first
        if references:
            body["reference_images"] = [{"url": link} for link in references]
        return body
    content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    for role, links in (("first_frame", [first]), ("last_frame", [last]), ("reference_image", references)):
        content += [{"type": "image_url", "image_url": {"url": link}, "role": role} for link in links if link]
    body.update(content=content, generate_audio=audio is not False)
    if model.startswith("seedance-2.5"):
        if first:
            ratio = "adaptive"
        if references:
            body["omni_reference_task_type"] = "auto"
    if ratio:
        body["ratio"] = ratio
    if seed is not None and model.startswith("seedance"):
        body["seed"] = seed
    return body


def _task_state(answer: dict[str, Any]) -> str:
    data = answer.get("data") if isinstance(answer.get("data"), dict) else {}
    return str(answer.get("status") or data.get("status") or "").lower()


def wait_for_video(key: str, answer: dict[str, Any]) -> tuple[str, str | None, str | None]:
    """``(task id, link, base64)`` of the finished clip. Looking is free, so a failed look is repeated."""
    data = answer.get("data") if isinstance(answer.get("data"), dict) else {}
    task = str(answer.get("id") or answer.get("task_id") or data.get("task_id") or "")
    if not task:
        raise FlatkeyError(f"Flatkey returned no task id. Look at {TASKS_URL} before trying again.", "empty_response")
    url = f"{base_url()}/videos/{urllib.parse.quote(task, safe='')}"
    end = time.monotonic() + VIDEO_TIMEOUT
    while True:
        state = _task_state(answer)
        if state in {"failed", "failure", "error", "cancelled", "canceled"}:
            error = answer.get("error")
            reason = error.get("message") if isinstance(error, dict) else error
            raise FlatkeyError(f"{reason or answer.get('message') or 'The clip failed.'} (task {task})", "job_failed")
        if state in {"completed", "done", "succeeded", "success"}:
            return (task, *result_of(answer))
        if time.monotonic() >= end:
            raise FlatkeyError(
                f"The clip is not ready after {int(VIDEO_TIMEOUT // 60)} minutes. It is still being made and is paid: "
                f"find task {task} at {TASKS_URL}. Do not order it again.", "timeout")
        time.sleep(POLL_SECONDS)
        try:
            answer = call(key, url)
        except urllib.error.HTTPError as error:
            if error.code != 429 and error.code < 500:
                raise FlatkeyError(f"{_error_text(error.read(), error.code)} (task {task})") from None
        except (OSError, ValueError) as error:
            logger.debug("Flatkey task %s: %s", task, error)


class FlatkeyVideos(videos.VideoGenProvider):
    name = "flatkey"
    display_name = "Flatkey"

    def is_available(self) -> bool:
        return bool(api_key())

    def list_models(self) -> list[dict[str, Any]]:
        return [
            {"id": model, "display": VIDEO_MODELS[model].name, "speed": "", "strengths": VIDEO_MODELS[model].strengths,
             "price": "", "modalities": ["text", "image"]}
            for model in usable(VIDEO_MODELS)
        ]

    def default_model(self) -> str:
        return next(iter(VIDEO_MODELS))

    def get_setup_schema(self) -> dict[str, Any]:
        return {"name": "Flatkey", "tag": "Seedance, Kling, Wan, MiniMax H3 and Grok with one key", **SETUP}

    def capabilities(self) -> dict[str, Any]:
        """Of the model in the settings: Hermes builds the tool's options from this."""
        known = VIDEO_MODELS[pick(None, "video_gen", VIDEO_MODELS)]
        notes = ["Every clip is paid from the user's Flatkey balance. Do not order the same clip twice."]
        if known.references:
            notes.append("Pass image_url as the first frame, or reference_image_urls, never both.")
        if known.shape == KLING:
            notes.append("This model has no aspect_ratio and no audio option; the shape follows image_url.")
        return {
            "modalities": ["text", "image"],
            "aspect_ratios": [] if known.shape == KLING else list(_VIDEO_RATIOS),
            "aspect_ratio_follows_input": True,
            "resolutions": list(known.resolutions),
            "default_resolution": known.resolution,
            "min_duration": known.seconds[0],
            "max_duration": known.seconds[1],
            "strict_duration": True,
            "supports_audio": known.shape != KLING,
            "supports_negative_prompt": False,
            "supports_seed": False,
            "supports_upscale": False,
            "supports_end_image": known.shape != GROK_VIDEO,
            "max_reference_images": known.references,
            "description_notes": notes,
        }

    def generate(self, prompt: str, *, model: str | None = None, image_url: str | None = None,
                 reference_image_urls: list[str] | None = None, duration: int | None = None,
                 aspect_ratio: str | None = None, resolution: str | None = None, negative_prompt: str | None = None,
                 audio: bool | None = None, seed: int | None = None, end_image_url: str | None = None,
                 **kwargs: Any) -> dict[str, Any]:
        prompt = (prompt or "").strip()
        model = pick(model, "video_gen", VIDEO_MODELS)
        ratio = (aspect_ratio or "").strip() or None
        seconds = int(duration) if duration else min(max(DEFAULT_SECONDS, VIDEO_MODELS[model].seconds[0]), VIDEO_MODELS[model].seconds[1])

        def fail(message: str, kind: str) -> dict[str, Any]:
            return videos.error_response(
                error=message, error_type=kind, provider=self.name, model=model, prompt=prompt, aspect_ratio=ratio or "")

        key = api_key()
        if not prompt:
            return fail("A prompt is required.", "invalid_argument")
        if not key:
            return fail(f"No Flatkey key. Sign in with `hermes auth add flatkey`, or set FLATKEY_API_KEY from {KEYS_URL}", "auth_required")
        if ratio is None and not image_url and not reference_image_urls and VIDEO_MODELS[model].shape != KLING:
            ratio = "16:9"
        try:
            body = video_request(
                model, prompt, seconds=seconds, resolution=(resolution or videos.DEFAULT_RESOLUTION).strip(), ratio=ratio,
                audio=audio, first=image_url, last=end_image_url, references=list(reference_image_urls or []), seed=seed)
        except FlatkeyError as error:
            return fail(f"{error} Nothing was ordered.", error.kind)
        try:
            task, link, data = wait_for_video(key, order(key, f"{base_url()}/videos", body, 120.0))
        except FlatkeyError as error:
            return fail(str(error), error.kind)
        if not link and not data:
            link = f"{base_url()}/videos/{urllib.parse.quote(task, safe='')}/content"
        try:
            saved = str(videos.save_b64_video(data, prefix="flatkey") if data else self._download(key, link))
        except Exception as error:
            logger.warning("Flatkey clip %s could not be saved: %s", task, error)
            if not link:
                return fail(f"The clip was made but could not be saved: {error} (task {task})", "io_error")
            saved = link
        return videos.success_response(
            video=saved, model=model, prompt=prompt, modality="image" if image_url or reference_image_urls else "text",
            aspect_ratio=ratio or "", duration=seconds, provider=self.name,
            extra={"resolution": body["resolution"], "task_id": task})

    @staticmethod
    def _download(key: str, link: str) -> Any:
        """The key goes along only to Flatkey's own address, never to another host's link."""
        ours = urllib.parse.urlsplit(link)[:2] == urllib.parse.urlsplit(base_url())[:2]
        headers = {"User-Agent": f"hermes-flatkey-image-video/{VERSION}"}
        if ours:
            headers["Authorization"] = f"Bearer {key}"
        return videos.save_url_video(link, prefix="flatkey", headers=headers, trusted_origin=ours)


def register(ctx: Any) -> None:
    ctx.register_image_gen_provider(FlatkeyImages())
    ctx.register_video_gen_provider(FlatkeyVideos())
