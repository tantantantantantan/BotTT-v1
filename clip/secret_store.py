"""Settings for one Windows user. API keys are encrypted with Windows DPAPI,
so the file is useless on another account or computer."""
import base64
import ctypes
import json
import os
import sys
from pathlib import Path


class _Blob(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_uint32), ("data", ctypes.POINTER(ctypes.c_char)),
    ]


def _dpapi(name, raw):
    source = _Blob(len(raw), ctypes.cast(
        ctypes.create_string_buffer(raw, len(raw)),
        ctypes.POINTER(ctypes.c_char),
    ))
    result = _Blob()
    call = getattr(ctypes.windll.crypt32, name)
    if not call(ctypes.byref(source), None, None, None, None, 0x1,
                ctypes.byref(result)):
        raise OSError(f"{name} failed")
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        free = ctypes.windll.kernel32.LocalFree
        free.argtypes = [ctypes.c_void_p]
        free(ctypes.cast(result.data, ctypes.c_void_p))


def protect(text):
    raw = text.encode("utf-8")
    if sys.platform == "win32":
        raw = _dpapi("CryptProtectData", raw)
    return base64.b64encode(raw).decode()


def unprotect(text):
    raw = base64.b64decode(text)
    if sys.platform == "win32":
        raw = _dpapi("CryptUnprotectData", raw)
    return raw.decode("utf-8")


def default_path():
    base = Path(os.environ.get("LOCALAPPDATA", str(Path.home())))
    return base / "AIClipMaker" / "settings.json"


class Settings:
    def __init__(self, path=None):
        self.path = Path(path or default_path())
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.data = data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            self.data = {}

        # Versions before 1.4 also stored keys of services no longer used.
        for name in ("key_free", "key_google"):
            if name in self.data:
                self.set(name, None)
        if (self.get("pending") or {}).get("mode", "paid") != "paid":
            self.set("pending", None)

    def get(self, name, default=None):
        return self.data.get(name, default)

    def set(self, name, value):
        if value is None:
            self.data.pop(name, None)
        else:
            self.data[name] = value
        self.path.parent.mkdir(parents=True, exist_ok=True)
        draft = self.path.with_suffix(".new")
        draft.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
        os.replace(draft, self.path)

    def get_key(self):
        try:
            return unprotect(self.data["key_paid"])
        except Exception:
            return ""

    def set_key(self, value):
        self.set("key_paid", protect(value) if value else None)
