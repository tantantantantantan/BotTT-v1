"""Video services behind one small interface: submit -> poll -> download.

A submit is never repeated automatically, because on the paid service each
one may cost money. Polling and downloading are safe to repeat.
"""
import base64
import os
import re
import struct
import time
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote, urlparse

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
    data: bytes = b""


def _message(data):
    if isinstance(data, list) and data:  # Google wraps errors in a list
        data = data[0]
    error = data.get("error") if isinstance(data, dict) else None
    if isinstance(error, dict):
        error = error.get("message")
    return str(error or "").strip()[:300]


class Provider:
    name = ""
    busy_hint = ""
    no_money = ""
    every = 8

    def __init__(self, key, session=None):
        self.key = key.strip()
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
            if code == 401 or "API key not valid" in detail:
                code, detail = 401, ""  # Google answers 400 for a bad key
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
                "ถ้าใช้แบบเสียเงิน ให้ดูประวัติในเว็บก่อนกดซ้ำ"
            )
        if not job:
            raise ClipError(f"{self.name} ไม่ส่งหมายเลขงานกลับมา")
        return str(job)

    def open_download(self, url):
        """Result files live on a public file host: no key is sent there."""
        if urlparse(url).scheme != "https":
            raise ClipError("ลิงก์ดาวน์โหลดไม่ปลอดภัย")
        return self.session.get(url, stream=True, timeout=TIMEOUT)


class FreeProvider(Provider):
    """CogVideoX-Flash on the Zhipu open platform (listed there as free)."""

    name = "CogVideoX-Flash (ฟรี)"
    busy_hint = "ตัวฟรีมีคนใช้มากหรือใช้ครบโควตาแล้ว รอสักครู่แล้วลองใหม่"
    no_money = "บัญชีนี้ยังใช้ตัวฟรีไม่ได้ กรุณาตรวจบัญชีในเว็บผู้ให้บริการ"
    BASE = "https://open.bigmodel.cn/api/paas/v4"
    MODEL = "cogvideox-flash"
    MAX_PROMPT = 512
    SIZES = {
        "9:16": "1080x1920", "16:9": "1920x1080", "1:1": "1024x1024",
        "3:4": "960x1280", "4:3": "1280x960",
    }

    def _submit(self, request):
        if len(request.prompt) > self.MAX_PROMPT:
            raise ClipError(
                f"ตัวฟรีรับคำสั่งไม่เกิน {self.MAX_PROMPT} ตัวอักษร "
                f"ตอนนี้ {len(request.prompt)} กรุณาตัดให้สั้นลง"
            )
        body = {
            "model": self.MODEL,
            "prompt": request.prompt,
            "size": self.SIZES[request.ratio],
            "duration": request.seconds,
            "fps": 30,
            "quality": "speed",
            "with_audio": request.sound,
        }
        image = request.image_data_url()
        if image:
            body["image_url"] = image
        url = f"{self.BASE}/videos/generations"
        try:
            return self._call("POST", url, json=body).get("id")
        except ClipError as ex:
            # The length is only documented for this service's paid model. A
            # refused request makes no clip, so ask again without it.
            if getattr(ex, "code", None) != 400:
                raise
            del body["duration"]
            return self._call("POST", url, json=body).get("id")

    def poll(self, job):
        data = self._call("GET", f"{self.BASE}/async-result/{job}")
        status = data.get("task_status")
        if status == "FAIL":
            raise ClipError(
                "สร้างคลิปไม่สำเร็จ ลองปรับคำสั่งแล้วสร้างใหม่\n"
                + _message(data)
            )
        if status != "SUCCESS":
            return PollResult()
        try:
            return PollResult(True, data["video_result"][0]["url"])
        except (KeyError, IndexError, TypeError):
            raise ClipError("ผู้ให้บริการไม่ส่งไฟล์คลิปกลับมา")


@dataclass
class PaidModel:
    id: str
    label: str
    resolution: str
    price_key: str
    # US dollars per second, seen on OpenRouter in December 2026.
    price: float
    sound: bool = True  # sound can be switched on and off
    service: str = "paid"  # which key it needs: "paid" is OpenRouter
    ratios: list = field(default_factory=lambda: list(RATIOS))

    def cost(self, seconds):
        return self.price * seconds


PAID_MODELS = [
    PaidModel(
        "x-ai/grok-imagine-video-1.5-lite", "Grok Imagine Lite (ประหยัด)",
        "720p", "cents_per_video_output_second_720p", 0.03,
    ),
    PaidModel(
        "gemini-omni-1.2-flash", "Google AI Studio (Gemini Omni)",
        "720p", "", 0.07, sound=False, service="google",
        ratios=["9:16", "16:9"],
    ),
    PaidModel(
        "google/gemini-omni-1.2-flash", "Gemini Omni ผ่าน OpenRouter",
        "720p", "duration_seconds_with_audio_720p", 0.0695,
        ratios=["9:16", "16:9"],
    ),
    PaidModel(
        "minimax/hailuo-3-max", "MiniMax Hailuo 3 Max (ไม่มีเสียง)",
        "768p", "duration_seconds_768p", 0.08, sound=False,
    ),
    PaidModel(
        "alibaba/wan-3.0", "Alibaba Wan 3.0",
        "720p", "duration_seconds_720p", 0.10,
    ),
]


def refresh_prices(session=None):
    """Update prices from OpenRouter's public list; keep old ones on error."""
    try:
        data = (session or requests).get(
            f"{PaidProvider.BASE}/videos/models", timeout=15
        ).json()["data"]
        live = {entry["id"]: entry.get("pricing_skus") or {} for entry in data}
        for model in PAID_MODELS:
            value = live.get(model.id, {}).get(model.price_key)
            if value is not None:
                scale = 100 if model.price_key.startswith("cents") else 1
                model.price = float(value) / scale
        return True
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return False


class PaidProvider(Provider):
    name = "OpenRouter"
    busy_hint = "OpenRouter จำกัดจำนวนงาน รอสักครู่แล้วลองใหม่"
    no_money = "เครดิต OpenRouter ไม่พอ กรุณาเติมเงินแล้วลองใหม่"
    BASE = "https://openrouter.ai/api/v1"
    HOSTS = ("openrouter.ai", "eu.openrouter.ai", "us.openrouter.ai")

    def __init__(self, key, model=None, session=None):
        super().__init__(key, session)
        self.model = model or PAID_MODELS[0]

    def _submit(self, request):
        body = {
            "model": self.model.id,
            "prompt": request.prompt,
            "aspect_ratio": request.ratio,
            "duration": request.seconds,
            "resolution": self.model.resolution,
        }
        if self.model.sound:
            body["generate_audio"] = request.sound
        image = request.image_data_url()
        if image:
            body["frame_images"] = [{
                "type": "image_url",
                "image_url": {"url": image},
                "frame_type": "first_frame",
            }]
        return self._call("POST", f"{self.BASE}/videos", json=body).get("id")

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


class GoogleProvider(Provider):
    """Gemini Omni with the customer's own Google AI Studio key."""

    name = "Google AI Studio"
    busy_hint = (
        "Google จำกัดจำนวนงาน หรือบัญชีนี้ยังไม่ได้เปิดการชำระเงิน "
        "ดูคู่มือหัวข้อ Google AI Studio"
    )
    no_money = "เครดิต Google ไม่พอ กรุณาเติมเงินแล้วลองใหม่"
    HOST = "generativelanguage.googleapis.com"
    BASE = f"https://{HOST}/v1beta"
    every = 15  # checking a job counts against the account's request limit

    def __init__(self, key, model=None, session=None):
        super().__init__(key, session)
        self.model = model or next(
            m for m in PAID_MODELS if m.service == "google"
        )

    def _headers(self):
        return {"x-goog-api-key": self.key, "Api-Revision": "2026-05-20"}

    def _submit(self, request):
        content = [{"type": "text", "text": request.prompt}]
        image = request.image_data_url()
        if image:
            kind, data = image[len("data:"):].split(";base64,")
            content.append({"type": "image", "mime_type": kind, "data": data})
        return self._call("POST", f"{self.BASE}/interactions", json={
            "model": self.model.id,
            "input": content,
            "background": True,
            "response_format": {
                "type": "video",
                "aspect_ratio": request.ratio,
                "duration": f"{request.seconds}s",
                "resolution": self.model.resolution,
                "delivery": "uri",
            },
        }).get("id")

    def poll(self, job):
        data = self._call(
            "GET", f"{self.BASE}/interactions/{quote(job, safe='')}"
        )
        status = data.get("status")
        if status in ("in_progress", "queued"):
            return PollResult()
        if status == "completed":
            for step in reversed(data.get("steps") or []):
                if step.get("type") != "model_output":
                    continue
                for item in step.get("content") or []:
                    if item.get("type") != "video":
                        continue
                    if item.get("data"):
                        return PollResult(
                            True, data=base64.b64decode(item["data"])
                        )
                    if item.get("uri"):
                        return PollResult(True, item["uri"])
        errors = data.get("errors") or [{}]
        raise ClipError(
            "Google ไม่ได้ส่งคลิปกลับมา ลองปรับคำสั่งหรือเปลี่ยนรูป\n"
            + (_message(data) or str(errors[0].get("message") or ""))[:300]
        )

    def open_download(self, url):
        # The file name is all that is taken from the address, so the key can
        # only go to Google's API.
        found = re.search(r"files/([A-Za-z0-9_-]+)", urlparse(url).path)
        if urlparse(url).netloc != self.HOST or not found:
            raise ClipError("ลิงก์ดาวน์โหลดไม่ใช่ของ Google")
        response = self.session.get(
            f"{self.BASE}/files/{found[1]}:download?alt=media",
            stream=True, timeout=TIMEOUT, allow_redirects=False,
            headers=self._headers(),
        )
        if 300 <= response.status_code < 400:
            # Google's file host: signed address, sent without the key.
            return super().open_download(response.headers["Location"])
        return response


SERVICES = {
    "free": FreeProvider, "paid": PaidProvider, "google": GoogleProvider,
}


def key_service(key):
    """Which service a key belongs to, or "" when its shape does not tell."""
    if key.startswith("sk-or-"):
        return "paid"
    if key.startswith(("AIza", "AQ.")):
        return "google"
    return ""


def _wait(seconds, stopped):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if stopped():
            raise Stopped()
        time.sleep(min(0.2, seconds))


def finish(provider, job, target, progress, stopped, every=None, limit=1800):
    """Wait for a submitted job and save it as an MP4 at `target`."""
    every = provider.every if every is None else every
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
                _download(provider, result, target, stopped)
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


def _download(provider, result, target, stopped):
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(".part")
    try:
        if result.data:
            part.write_bytes(result.data)
        else:
            _fetch(provider, result.url, part, stopped)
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
