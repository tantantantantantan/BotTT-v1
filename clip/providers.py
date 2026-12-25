"""OpenRouter's video service: submit -> poll -> download.

A submit is never repeated automatically, because each one may cost money. Polling and downloading are safe to repeat.
"""
import base64
import os
import struct
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

import requests

TIMEOUT = 60
MAX_IMAGE_MB = 5
IMAGE_TYPES = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
}
RATIOS = ["9:16", "1:1", "16:9", "3:4", "4:3"]


class ClipError(Exception):
    """Message is shown to the customer as it is."""


class Stopped(Exception):
    pass


@dataclass
class ClipRequest:
    prompt: str
    ratio: str = "9:16"
    seconds: int = 10
    sound: bool = True
    image: str = ""
    resolution: str = "720p"

    def image_data_url(self):
        if not self.image:
            return ""
        path = Path(self.image)
        kind = IMAGE_TYPES.get(path.suffix.lower())
        if kind is None:
            raise ClipError("รูปต้องเป็นไฟล์ JPG หรือ PNG")
        try:
            data = path.read_bytes()
        except OSError:
            raise ClipError("เปิดไฟล์รูปไม่ได้ กรุณาเลือกรูปใหม่")
        if len(data) > MAX_IMAGE_MB * 1024 * 1024:
            raise ClipError(f"รูปต้องไม่เกิน {MAX_IMAGE_MB} MB")
        return f"data:{kind};base64," + base64.b64encode(data).decode()


@dataclass
class PollResult:
    done: bool = False
    url: str = ""


def _message(data):
    error = data.get("error") if isinstance(data, dict) else None
    if isinstance(error, dict):
        error = error.get("message")
    return str(error or "").strip()[:300]


@dataclass
class Quality:
    label: str
    resolution: str
    price_key: str
    # US dollars per second, seen on OpenRouter in December 2026.
    price: float


@dataclass
class Model:
    id: str
    label: str
    qualities: list  # best first
    sound: bool = True  # sound can be switched on and off
    # Uses the picture as guidance; the others start the clip on it.
    reference: bool = True
    ratios: list = field(default_factory=lambda: list(RATIOS))


MODELS = [
    Model("google/gemini-omni-1.2-flash", "Gemini Omni (เหมาะกับรีวิว)", [
        Quality("คมชัด 720p", "720p",
                "duration_seconds_with_audio_720p", 0.0695),
        Quality("ประหยัด 360p", "360p",
                "duration_seconds_with_audio_360p", 0.0232),
    ], sound=False, ratios=["9:16", "16:9"]),
    Model("x-ai/grok-imagine-video-1.5-lite", "Grok Lite (ราคาเบา)", [
        Quality("คมชัด 720p", "720p",
                "cents_per_video_output_second_720p", 0.03),
        Quality("ประหยัด 480p", "480p",
                "cents_per_video_output_second_480p", 0.02),
    ], reference=False),
    Model("meta/muse-video-2", "Meta Muse Video 2", [
        Quality("คมชัด 720p", "720p", "video_output_seconds_720p", 0.08),
    ], sound=False),
    Model("alibaba/wan-3.0", "Alibaba Wan 3.0", [
        Quality("คมชัด 720p", "720p", "duration_seconds_720p", 0.10),
        Quality("ประหยัด 480p", "480p", "duration_seconds_480p", 0.05),
    ]),
]


def refresh_prices(session=None):
    """Update prices from OpenRouter's public list; keep old ones on error."""
    try:
        data = (session or requests).get(
            f"{OpenRouter.BASE}/videos/models", timeout=15
        ).json()["data"]
        live = {entry["id"]: entry.get("pricing_skus") or {} for entry in data}
        for model in MODELS:
            for quality in model.qualities:
                value = live.get(model.id, {}).get(quality.price_key)
                if value is not None:
                    cents = quality.price_key.startswith("cents")
                    quality.price = float(value) / (100 if cents else 1)
        return True
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return False


class OpenRouter:
    name = "OpenRouter"
    busy_hint = "OpenRouter จำกัดจำนวนงาน รอสักครู่แล้วลองใหม่"
    no_money = "เครดิต OpenRouter ไม่พอ กรุณาเติมเงินแล้วลองใหม่"
    BASE = "https://openrouter.ai/api/v1"
    HOSTS = ("openrouter.ai", "eu.openrouter.ai", "us.openrouter.ai")

    def __init__(self, key, model=None, session=None):
        self.key = key.strip()
        self.model = model or MODELS[0]
        self.session = session or requests.Session()
        if not self.key:
            raise ClipError("กรุณาวาง API Key ก่อน")
        if not self.key.isascii() or any(c.isspace() for c in self.key):
            raise ClipError("API Key ไม่ถูกต้อง กรุณาคัดลอกมาใหม่")

    def _headers(self):
        return {"Authorization": f"Bearer {self.key}"}

    def _call(self, method, url, **kwargs):
        # Redirects are refused so the key only ever reaches this service.
        response = self.session.request(
            method, url, timeout=TIMEOUT, allow_redirects=False,
            headers=self._headers(), **kwargs,
        )
        try:
            data = response.json()
        except ValueError:
            data = {}
        code = response.status_code
        if code >= 500:
            raise requests.HTTPError(f"HTTP {code}", response=response)
        if code >= 300:
            detail = _message(data)
            text = {
                401: "API Key ไม่ถูกต้องหรือหมดอายุ",
                402: self.no_money,
                403: "API Key นี้ไม่มีสิทธิ์ใช้งาน",
                429: self.busy_hint,
            }.get(code) or f"{self.name} ไม่รับคำสั่ง (HTTP {code})"
            error = ClipError(text + (f"\n{detail}" if detail else ""))
            error.code = code
            raise error
        return data if isinstance(data, dict) else {}

    def submit(self, request):
        try:
            job = self._submit(request)
        except requests.RequestException:
            raise ClipError(
                f"ติดต่อ {self.name} ไม่สำเร็จ ตรวจอินเทอร์เน็ตแล้วลองใหม่\n"
                "ดูประวัติในเว็บ OpenRouter ก่อนกดซ้ำ เพราะอาจคิดเงินไปแล้ว"
            )
        if not job:
            raise ClipError(f"{self.name} ไม่ส่งหมายเลขงานกลับมา")
        return str(job)

    def _submit(self, request):
        body = {
            "model": self.model.id,
            "prompt": request.prompt,
            "aspect_ratio": request.ratio,
            "duration": request.seconds,
            "resolution": request.resolution,
        }
        if self.model.sound:
            body["generate_audio"] = request.sound
        image = request.image_data_url()
        if image:
            part = {"type": "image_url", "image_url": {"url": image}}
            if self.model.reference:
                body["input_references"] = [part]
            else:
                body["frame_images"] = [{**part, "frame_type": "first_frame"}]
        return self._call("POST", f"{self.BASE}/videos", json=body).get("id")

    def spending(self):
        """(dollars used this month, dollars left or None without a limit)"""
        data = self._call("GET", f"{self.BASE}/key").get("data") or {}
        left = data.get("limit_remaining")
        return (
            float(data.get("usage_monthly") or 0),
            None if left is None else float(left),
        )

    def poll(self, job):
        data = self._call("GET", f"{self.BASE}/videos/{job}")
        status = data.get("status")
        if status in ("failed", "cancelled", "expired"):
            raise ClipError("สร้างคลิปไม่สำเร็จ\n" + _message(data))
        if status != "completed":
            return PollResult()
        try:
            return PollResult(True, data["unsigned_urls"][0])
        except (KeyError, IndexError, TypeError):
            raise ClipError("OpenRouter ไม่ส่งไฟล์คลิปกลับมา")

    def open_download(self, url):
        # The key may only go to OpenRouter (it can name a regional host).
        parts = urlparse(url)
        if (
            parts.scheme != "https"
            or parts.netloc not in self.HOSTS
            or not parts.path.startswith("/api/v1/videos/")
        ):
            raise ClipError("ลิงก์ดาวน์โหลดไม่ใช่ของ OpenRouter")
        return self.session.get(
            url, stream=True, timeout=TIMEOUT, allow_redirects=False,
            headers=self._headers(),
        )


def _wait(seconds, stopped):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if stopped():
            raise Stopped()
        time.sleep(min(0.2, seconds))


def finish(provider, job, target, progress, stopped, every=8, limit=1800):
    """Wait for a submitted job and save it as an MP4 at `target`."""
    started = time.monotonic()
    failures = 0
    while True:
        if stopped():
            raise Stopped()
        try:
            result = provider.poll(job)
            failures = 0
            if result.done:
                progress("กำลังดาวน์โหลดคลิป")
                _download(provider, result.url, target, stopped)
                return target
        except requests.RequestException:
            failures += 1
        except ClipError as ex:
            # Too many polls is not a failed clip; slow down and go on.
            if getattr(ex, "code", None) != 429:
                raise
            failures += 1
        if failures >= 8:
            raise TimeoutError(
                "เชื่อมต่อไม่ได้หลายครั้ง คลิปอาจเสร็จแล้ว "
                "กดรับคลิปที่ค้างอยู่ภายหลังได้"
            )
        passed = int(time.monotonic() - started)
        if passed > limit:
            raise TimeoutError(
                "ใช้เวลานานกว่าปกติ กดรับคลิปที่ค้างอยู่ภายหลังได้"
            )
        progress(f"กำลังสร้างคลิป {passed // 60}:{passed % 60:02d} นาที")
        _wait(every * (1 + min(failures, 3)), stopped)


def _download(provider, url, target, stopped):
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".part")
    try:
        _fetch(provider, url, part, stopped)
        with open(part, "rb") as handle:
            if handle.read(12)[4:8] != b"ftyp":
                raise ClipError("ไฟล์ที่ได้ไม่ใช่วิดีโอ MP4")
        os.replace(part, target)
    finally:
        part.unlink(missing_ok=True)


def _fetch(provider, url, part, stopped):
    with provider.open_download(url) as response:
        response.raise_for_status()
        if response.status_code != 200:
            raise requests.HTTPError(f"HTTP {response.status_code}")
        with open(part, "wb") as handle:
            for chunk in response.iter_content(1 << 16):
                if stopped():
                    raise Stopped()
                handle.write(chunk)


def mp4_seconds(path):
    """Real clip length from the file header, or None if not found."""
    try:
        data = Path(path).read_bytes()
        at = data.index(b"mvhd") + 4
        if data[at] == 1:
            scale, length = struct.unpack(">IQ", data[at + 20:at + 32])
        else:
            scale, length = struct.unpack(">II", data[at + 12:at + 20])
        return length / scale
    except (OSError, ValueError, IndexError, struct.error,
            ZeroDivisionError):
        return None
