"""AI Clip Maker against a fake service: no network, no real key."""
import base64
import json
import struct
import time

import pytest

requests = pytest.importorskip("requests")

from clip import product_link, prompts, providers  # noqa: E402
from clip.secret_store import Settings  # noqa: E402

MP4 = b"\0\0\0\x18ftypmp42" + b"\0" * 12 + b"\0\0\0\x6cmvhd" + (
    b"\0" * 12 + struct.pack(">II", 1000, 10000) + b"\0" * 80
)
JOB = "https://openrouter.ai/api/v1/videos/j1"


class Reply:
    def __init__(self, data=None, code=200, body=b""):
        self.data, self.status_code, self.body = data, code, body

    def json(self):
        if self.data is None:
            raise ValueError("not json")
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))

    def iter_content(self, _size):
        yield self.body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False


class FakeSession:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    def get(self, url, **kwargs):
        return self.request("GET", url, **kwargs)


def finish(provider, job, target, **kwargs):
    return providers.finish(
        provider, job, target, lambda _: None, lambda: False, every=0, **kwargs
    )


@pytest.mark.parametrize("url", [
    "https://evil.example/api/v1/videos/x", "http://openrouter.ai/api/v1/videos/x",
    "https://openrouter.ai.evil.example/api/v1/videos/x",
    "https://openrouter.ai@evil.example/api/v1/videos/x",
])
def test_paid_key_stays_with_openrouter(url):
    session = FakeSession()
    with pytest.raises(providers.ClipError):
        providers.OpenRouter("k", session=session).open_download(url)
    assert not session.calls


@pytest.mark.parametrize("failure", [requests.Timeout(), Reply({}, 503)])
def test_submit_is_sent_once(failure):
    session = FakeSession(failure)
    with pytest.raises(providers.ClipError):
        providers.OpenRouter("k", session=session).submit(
            providers.ClipRequest("x")
        )
    assert len(session.calls) == 1


@pytest.mark.parametrize("code, text", [
    (401, "API Key"), (402, "เครดิต"), (429, "รอสักครู่"),
    (400, "bad size"), (302, "302"),
])
def test_errors_are_explained(code, text):
    session = FakeSession(Reply({"error": {"message": "bad size"}}, code))
    with pytest.raises(providers.ClipError, match=text):
        providers.OpenRouter("k", session=session).submit(
            providers.ClipRequest("x")
        )


def test_live_prices(monkeypatch):
    model = providers.MODELS[1]
    for quality in model.qualities:
        monkeypatch.setattr(quality, "price", 1.0)
    session = FakeSession(Reply({"data": [{
        "id": model.id,
        "pricing_skus": {q.price_key: "4" for q in model.qualities},
    }]}))
    assert providers.refresh_prices(session)
    assert [q.price for q in model.qualities] == [0.04, 0.04]
    assert not providers.refresh_prices(FakeSession(requests.Timeout()))


def test_spending():
    session = FakeSession(
        Reply({"data": {"usage_monthly": 1.5, "limit_remaining": None}}),
        Reply({"data": {"usage_monthly": 2, "limit_remaining": 3}}),
    )
    provider = providers.OpenRouter("k", session=session)
    assert provider.spending() == (1.5, None)
    assert provider.spending() == (2.0, 3.0)


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    widgets = pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    from clip.window import ClipWindow

    app = widgets.QApplication.instance() or widgets.QApplication([])
    monkeypatch.setattr(providers, "refresh_prices", lambda *_: False)
    monkeypatch.setattr(
        providers.OpenRouter, "spending", lambda _: (1.5, 3.25)
    )
    win = ClipWindow(None, Settings(tmp_path / "s.json"), tmp_path / "clips")

    def wait():
        win.worker.join(10)
        end = time.monotonic() + 2
        while win.stop_button.isVisibleTo(win) and time.monotonic() < end:
            app.processEvents()

    win.wait = wait
    return win


def test_window_keeps_edited_prompt(window):
    window.name_edit.setText("soap")
    assert "soap" in window.prompt_edit.toPlainText()
    window.prompt_edit.setPlainText("my own words")
    window.name_edit.setText("shoes")
    assert window.prompt_edit.toPlainText() == "my own words"


def test_window_recovers_a_paid_clip(window, monkeypatch):
    """Connection lost after paying: collect later, never pay twice."""
    session = FakeSession(
        Reply({"id": "j1"}, 202), *[requests.ConnectionError()] * 8,
    )
    monkeypatch.setattr(providers.requests, "Session", lambda: session)
    monkeypatch.setattr(providers, "_wait", lambda *_: None)
    monkeypatch.setattr(window, "edit_key", lambda: False)
    window.create()
    assert not session.calls

    window.settings.set_key("k")
    window.create()
    window.wait()
    assert window.settings.get("pending") == {"mode": "paid", "job": "j1"}
    assert not window.create_button.isEnabled()

    session.replies = [
        Reply({"status": "completed", "unsigned_urls": [JOB + "/content"]}),
        Reply(body=MP4),
    ]
    window.collect_pending()
    window.wait()
    assert window.settings.get("pending") is None
    assert window.last_clip.exists() and "10.0" in window.status.text()
    assert window.create_button.isEnabled()
    assert sum(c[0] == "POST" for c in session.calls) == 1


def test_broken_settings_file(tmp_path):
    (tmp_path / "s.json").write_text("{oops")
    settings = Settings(tmp_path / "s.json")
    assert settings.get_key() == ""
    settings.set("ratio", "1:1")
    assert json.loads((tmp_path / "s.json").read_text()) == {"ratio": "1:1"}


SHOPEE = (
    "https://shopee.co.th/Dr.PONG-Fish-Oil-%E0%B8%9B%E0%B8%A5%E0%B8%B2"
    "-i.6583190.18377662250?extraParams=%7B%22display_model_id%22%3A33%7D"
    "&image_ids=th-11134207-81ztq-mkb50lzwphc2f3"
)


def page(url, text):
    reply = Reply(body=text.encode())
    reply.url = url
    return reply


def test_shopee_link_needs_no_page():
    session = FakeSession(Reply(body=b"picture"))
    assert product_link.fetch(SHOPEE, session) == (
        "Dr.PONG Fish Oil ปลา", b"picture"
    )
    assert session.calls[0][1] == (
        "https://down-th.img.susercontent.com/file/"
        "th-11134207-81ztq-mkb50lzwphc2f3"
    )


def test_other_links():
    html = (
        '<meta property="og:title" content="Nice &amp; soap">'
        '<meta property="og:image" content="/a.webp">'
    )
    session = FakeSession(
        page("https://shop.example/p/1", html), Reply(body=b"webp")
    )
    assert product_link.fetch("https://shop.example/p/1", session) == (
        "Nice & soap", b"webp"
    )
    assert session.calls[1][1] == "https://shop.example/a.webp"

    # Blocked shop page behind a short link: its own logo is not the product.
    session = FakeSession(page(
        "https://www.lazada.co.th/products/red-shoes-i12-s34.html",
        html.replace("/a.webp", "https://lazada.example/logo.png"),
    ))
    assert product_link.fetch("https://s.lazada.co.th/x", session) == (
        "red shoes", b""
    )
    assert product_link.fetch(
        "https://shop.example/p", FakeSession(requests.Timeout())
    ) == ("", b"")


def picture_bytes(color="red"):
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QColor, QImage

    image = QImage(3000, 1500, QImage.Format.Format_ARGB32)
    image.fill(QColor(color))
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())


def test_window_link_fills_name_and_picture(window, monkeypatch):
    monkeypatch.setattr(
        product_link, "fetch", lambda _: ("Fish Oil", picture_bytes())
    )
    window.name_edit.setText(SHOPEE)
    assert "http" not in window.prompt_edit.toPlainText()
    window._on_product("https://old.example", "old", b"")
    window.link = SHOPEE
    window._on_product(SHOPEE, *product_link.fetch(SHOPEE))
    assert window.name_edit.text() == "Fish Oil"
    text = window.prompt_edit.toPlainText()
    assert "Fish Oil" in text and "supplied picture" in text
    request = providers.ClipRequest("x", image=window.image_path)
    assert request.image_data_url().startswith("data:image/jpeg")

    window.set_image("")
    assert "supplied picture" not in window.prompt_edit.toPlainText()
    window.link = SHOPEE
    window.name_edit.setText(SHOPEE)
    window._on_product(SHOPEE, "Fish Oil", b"not a picture")
    assert "คัดลอกรูปภาพ" in window.status.text()


def test_window_pastes_a_copied_picture(window):
    from PySide6.QtGui import QImage
    from PySide6.QtWidgets import QApplication

    QApplication.clipboard().clear()
    window.paste_image()
    assert not window.image_path and "คัดลอก" in window.status.text()
    QApplication.clipboard().setImage(QImage.fromData(picture_bytes()))
    window.paste_image()
    assert QImage(window.image_path).width() == 1920


@pytest.mark.parametrize("model", providers.MODELS, ids=lambda m: m.id)
def test_clip_with_picture(tmp_path, model):
    picture = tmp_path / "p.jpg"
    picture.write_bytes(b"jpg")
    session = FakeSession(
        Reply({"id": "j1", "status": "pending"}, 202),
        requests.ConnectionError(),
        Reply({"status": "completed",
               "unsigned_urls": [JOB + "/content?index=0"]}),
        Reply(body=MP4),
    )
    provider = providers.OpenRouter("k", model, session)
    job = provider.submit(
        providers.ClipRequest("hello", "9:16", 10, image=str(picture))
    )
    path = finish(provider, job, tmp_path / "out" / "a.mp4")
    assert providers.mp4_seconds(path) == 10
    assert [p.name for p in path.parent.iterdir()] == ["a.mp4"]
    body = session.calls[0][2]["json"]
    assert (body["aspect_ratio"], body["duration"]) == ("9:16", 10)
    # Packshots only guide the clip, unless the model cannot do that.
    used, other = "input_references", "frame_images"
    if not model.reference:
        used, other = other, used
    url = body[used][0]["image_url"]["url"]
    assert base64.b64decode(url.split(",")[1]) == b"jpg"
    assert other not in body
    assert ("generate_audio" in body) == model.sound
    assert all(c[2]["allow_redirects"] is False for c in session.calls)


def test_broken_download_leaves_nothing(tmp_path):
    session = FakeSession(
        Reply({"status": "completed", "unsigned_urls": [JOB + "/content"]}),
        Reply(body=b"<html>not a video"),
    )
    with pytest.raises(providers.ClipError):
        finish(providers.OpenRouter("k", session=session), "j",
               tmp_path / "a.mp4")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("seconds", [5, 10])
def test_templates_fill_the_clip(seconds):
    for index, template in enumerate(prompts.TEMPLATES[:-1]):
        text = prompts.build(
            index, "my {detail} soap", "handmade", "reference", seconds, "ดี"
        )
        assert "my {detail} soap" in text and "Handmade." in text
        assert f"-{seconds}s]" in text and "[0-" in text
        assert ('"ดี"' in text) == bool(template.voice)
        assert '"ดี"' not in prompts.build(index, speech="ดี", sound=False)
        assert prompts.DEFAULT_NAME in prompts.build(index)
    assert prompts.build(len(prompts.TEMPLATES) - 1, "x", "y") == ""


def test_window_form_changes_the_prompt(window):
    def text():
        return window.prompt_edit.toPlainText()

    window.model_box.setCurrentIndex(3)
    window.speech_edit.setText("ลองดูนะ")
    assert "ลองดูนะ" in text() and "10s]" in text()
    window.seconds_box.setCurrentIndex(1)
    assert "10s]" not in text()
    window.sound_box.setChecked(False)
    assert "ลองดูนะ" not in text() and not window.speech_edit.isEnabled()
    window.model_box.setCurrentIndex(0)  # always has sound, two shapes
    assert window.sound_box.isChecked() and "ลองดูนะ" in text()
    assert not window.ratio_group.button(1).isEnabled()


def test_key_popup(window, monkeypatch):
    from clip.key_dialog import KeyDialog

    assert window.key_button.text() == "ใส่ API Key"
    dialog = KeyDialog(window.settings)
    for wrong in ("", "AQ.google", "sk-or-a b"):
        dialog.key_edit.setText(wrong)
        dialog.save()
        assert "sk-or-" in dialog.error.text()
    assert window.settings.get_key() == ""
    dialog.key_edit.setText(" sk-or-one ")
    dialog.save()
    assert window.settings.get_key() == "sk-or-one"

    dialog = KeyDialog(window.settings)
    assert dialog.key_edit.text() == "sk-or-one"
    dialog.key_edit.setText("sk-or-two")
    dialog.reject()
    assert window.settings.get_key() == "sk-or-one"
    monkeypatch.setattr(KeyDialog, "exec", lambda self: None)
    assert window.edit_key() and "แก้ไข" in window.key_button.text()
    dialog.delete()
    assert not window.edit_key()


def test_old_settings_are_cleaned(tmp_path):
    path = tmp_path / "s.json"
    path.write_text(json.dumps({
        "key_free": "x", "key_google": "y", "ratio": "1:1",
        "pending": {"mode": "google", "job": "g"},
    }))
    assert Settings(path).data == {"ratio": "1:1"}
    assert json.loads(path.read_text()) == {"ratio": "1:1"}


def test_window_cost_control(window):
    window.model_box.setCurrentIndex(0)
    assert "$0.70" in window.create_button.text()
    window.quality_box.setCurrentIndex(1)
    window.seconds_box.setCurrentIndex(1)
    assert "$0.12" in window.create_button.text()
    assert window.quality().resolution == "360p"
    window._show_spending("\nเดือนนี้ใช้ไป $1.50")
    assert "43 คลิป" in window.cost_hint.text().replace("ราว ", "")
    assert "$1.50" in window.cost_hint.text()
    window.model_box.setCurrentIndex(2)  # has one quality only
    assert window.quality().resolution == "720p"
