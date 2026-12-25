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


def test_free_clip(tmp_path):
    session = FakeSession(
        Reply({"id": "f1", "task_status": "PROCESSING"}),
        Reply({"task_status": "PROCESSING"}),
        requests.ConnectionError(),
        Reply({"task_status": "SUCCESS",
               "video_result": [{"url": "https://files.example/x.mp4"}]}),
        Reply(body=MP4),
    )
    provider = providers.FreeProvider(" key ", session)
    job = provider.submit(providers.ClipRequest("hello", "1:1", 10))
    path = finish(provider, job, tmp_path / "out" / "a.mp4")

    body = session.calls[0][2]["json"]
    assert body["model"] == "cogvideox-flash" and body["duration"] == 10
    assert body["size"] == "1024x1024" and "image_url" not in body
    assert providers.mp4_seconds(path) == 10
    # The key is never sent to the public file host.
    assert "headers" not in session.calls[-1][2]
    assert [p.name for p in path.parent.iterdir()] == ["a.mp4"]


def test_paid_clip_with_picture(tmp_path):
    picture = tmp_path / "p.png"
    picture.write_bytes(b"png")
    session = FakeSession(
        Reply({"id": "j1", "status": "pending"}, 202),
        Reply({"status": "completed",
               "unsigned_urls": [JOB + "/content?index=0"]}),
        Reply(body=MP4),
    )
    provider = providers.PaidProvider("k", session=session)
    job = provider.submit(
        providers.ClipRequest("hello", "9:16", 10, image=str(picture))
    )
    finish(provider, job, tmp_path / "a.mp4")
    body = session.calls[0][2]["json"]
    assert (body["aspect_ratio"], body["duration"]) == ("9:16", 10)
    url = body["frame_images"][0]["image_url"]["url"]
    assert base64.b64decode(url.split(",")[1]) == b"png"
    assert all(c[2]["allow_redirects"] is False for c in session.calls)


@pytest.mark.parametrize("url", [
    "https://evil.example/api/v1/videos/x", "http://openrouter.ai/api/v1/videos/x",
    "https://openrouter.ai.evil.example/api/v1/videos/x",
    "https://openrouter.ai@evil.example/api/v1/videos/x",
])
def test_paid_key_stays_with_openrouter(url):
    session = FakeSession()
    with pytest.raises(providers.ClipError):
        providers.PaidProvider("k", session=session).open_download(url)
    assert not session.calls


@pytest.mark.parametrize("failure", [requests.Timeout(), Reply({}, 503)])
def test_submit_is_sent_once(failure):
    session = FakeSession(failure)
    with pytest.raises(providers.ClipError):
        providers.PaidProvider("k", session=session).submit(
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
        providers.PaidProvider("k", session=session).submit(
            providers.ClipRequest("x")
        )


def test_broken_download_leaves_nothing(tmp_path):
    ready = {"task_status": "SUCCESS",
             "video_result": [{"url": "https://files.example/x"}]}
    session = FakeSession(Reply(ready), Reply(body=b"<html>not a video"))
    with pytest.raises(providers.ClipError):
        finish(providers.FreeProvider("k", session), "j", tmp_path / "a.mp4")
    assert list(tmp_path.iterdir()) == []


def test_prompts():
    text = prompts.build(0, "my {detail} soap", "handmade")
    assert "my {detail} soap" in text and "Handmade." in text
    for index in range(len(prompts.TEMPLATES) - 1):
        assert prompts.DEFAULT_NAME in prompts.build(index)
    assert prompts.build(len(prompts.TEMPLATES) - 1, "x", "y") == ""


def test_live_prices(monkeypatch):
    model = providers.PAID_MODELS[0]
    monkeypatch.setattr(model, "price", 1.0)
    session = FakeSession(Reply({"data": [
        {"id": model.id, "pricing_skus": {model.price_key: "4"}}]}))
    assert providers.refresh_prices(session)
    assert model.cost(10) == pytest.approx(0.4)
    assert not providers.refresh_prices(FakeSession(requests.Timeout()))


@pytest.fixture
def window(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    widgets = pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    from clip.window import ClipWindow

    app = widgets.QApplication.instance() or widgets.QApplication([])
    monkeypatch.setattr(providers, "refresh_prices", lambda *_: False)
    win = ClipWindow(None, Settings(tmp_path / "s.json"), tmp_path / "clips")

    def wait():
        win.worker.join(10)
        end = time.monotonic() + 2
        while win.stop_button.isVisibleTo(win) and time.monotonic() < end:
            app.processEvents()

    win.wait = wait
    return win


def test_window_switch_keeps_both_keys(window, tmp_path):
    window.key_edit.setText("free-key")
    window._set_mode("paid")
    assert window.key_edit.text() == ""
    window.key_edit.setText("paid-key")
    window._set_mode("free")
    assert window.key_edit.text() == "free-key"
    again = Settings(tmp_path / "s.json")
    assert again.get_key("paid") == "paid-key"
    assert "paid-key" not in (tmp_path / "s.json").read_text()


def test_window_keeps_edited_prompt(window):
    window.name_edit.setText("soap")
    assert "soap" in window.prompt_edit.toPlainText()
    window.prompt_edit.setPlainText("my own words")
    window.name_edit.setText("shoes")
    assert window.prompt_edit.toPlainText() == "my own words"


def test_window_limits_shapes_to_the_model(window):
    window._set_mode("paid")
    window.ratio_group.button(1).setChecked(True)
    window.model_box.setCurrentIndex(1)
    assert window.ratio() == "9:16"
    assert not window.ratio_group.button(1).isEnabled()


def test_window_recovers_a_paid_clip(window, monkeypatch):
    """Connection lost after paying: collect later, never pay twice."""
    session = FakeSession(
        Reply({"id": "j1"}, 202), *[requests.ConnectionError()] * 8,
    )
    monkeypatch.setattr(providers.requests, "Session", lambda: session)
    monkeypatch.setattr(providers, "_wait", lambda *_: None)
    window.create()
    assert "API Key" in window.status.text()

    window._set_mode("paid")
    window.key_edit.setText("k")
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
    assert settings.get_key("free") == ""
    settings.set("ratio", "1:1")
    assert json.loads((tmp_path / "s.json").read_text()) == {"ratio": "1:1"}


GOOGLE = "https://generativelanguage.googleapis.com/v1beta"


def google_done(**video):
    return Reply({"status": "completed", "steps": [
        {"type": "model_output", "content": [{"type": "video", **video}]},
    ]})


def test_google_clip(tmp_path):
    picture = tmp_path / "p.jpg"
    picture.write_bytes(b"jpg")
    session = FakeSession(
        Reply({"id": "g1", "status": "in_progress"}),
        Reply({"status": "in_progress"}),
        google_done(uri=GOOGLE + "/files/abc:download?alt=media"),
        Reply(code=302), Reply(body=MP4),
    )
    session.replies[3].headers = {"Location": "https://files.example/x"}
    provider = providers.GoogleProvider("k", session=session)
    job = provider.submit(
        providers.ClipRequest("hello", "9:16", 10, image=str(picture))
    )
    finish(provider, job, tmp_path / "a.mp4")
    first = session.calls[0]
    assert first[1] == GOOGLE + "/interactions"
    assert first[2]["headers"]["x-goog-api-key"] == "k"
    assert first[2]["json"]["response_format"]["duration"] == "10s"
    assert first[2]["json"]["input"][1] == {
        "type": "image", "mime_type": "image/jpeg",
        "data": base64.b64encode(b"jpg").decode(),
    }
    assert session.calls[3][1] == GOOGLE + "/files/abc:download?alt=media"
    assert "headers" not in session.calls[4][2]


def test_google_inline_clip_and_refusal(tmp_path):
    data = base64.b64encode(MP4).decode()
    provider = providers.GoogleProvider("k", session=FakeSession(
        google_done(data=data),
        Reply({"status": "completed", "steps": []}),
        Reply({"status": "failed", "errors": [{"message": "blocked"}]}),
    ))
    path = finish(provider, "g1", tmp_path / "a.mp4")
    assert providers.mp4_seconds(path) == 10
    for text in ("Google", "blocked"):
        with pytest.raises(providers.ClipError, match=text):
            provider.poll("g1")


def test_google_key_stays_with_google_and_errors():
    # The exact shape the live service returns for a wrong key.
    session = FakeSession(Reply([{"error": {
        "code": 400, "status": "INVALID_ARGUMENT",
        "message": "API key not valid. Please pass a valid API key."}}], 400))
    provider = providers.GoogleProvider("k", session=session)
    with pytest.raises(providers.ClipError, match="API Key ไม่ถูกต้อง") as ex:
        provider.submit(providers.ClipRequest("x"))
    assert ex.value.code == 401
    with pytest.raises(providers.ClipError):
        provider.open_download("https://evil.example/files/abc")
    assert len(session.calls) == 1


def test_window_keeps_each_service_key_apart(window):
    window._set_mode("paid")
    window.key_edit.setText("router-key")
    index = [m.service for m in providers.PAID_MODELS].index("google")
    window.model_box.setCurrentIndex(index)
    assert window.key_edit.text() == "" and "0.70" in window.mode_hint.text()
    window.key_edit.setText("google-key")
    provider = window._provider(window.service())
    assert isinstance(provider, providers.GoogleProvider)
    assert provider.key == "google-key"
    assert window._provider("paid").key == "router-key"
    window.model_box.setCurrentIndex(0)
    assert window.key_edit.text() == "router-key"
    window._set_mode("free")
    window._set_mode("paid")
    assert window.settings.get_key("google") == "google-key"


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
    assert "Fish Oil" in text and "in the picture" in text
    request = providers.ClipRequest("x", image=window.image_path)
    assert request.image_data_url().startswith("data:image/jpeg")

    window.set_image("")
    assert "in the picture" not in window.prompt_edit.toPlainText()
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


def test_window_never_sends_a_key_to_the_wrong_service(window, monkeypatch):
    monkeypatch.setattr(window, "_start", lambda *_a, **_k: pytest.fail())
    window.key_edit.setText("AQ.fake")
    window.create()
    assert window.service() == "google" and window.mode == "paid"
    assert window.key_edit.text() == "AQ.fake"
    assert window.settings.get_key("free") == ""
    assert "ยังไม่ได้สร้างคลิป" in window.status.text()
    window.free_button.click()
    assert window.mode == "free" and "Google" not in window.status.text()
    window.key_edit.setText("sk-or-fake")
    window.create()
    assert window.service() == "paid"
    assert window.settings.get_key("google") == "AQ.fake"


def test_free_limits():
    bad = Reply({"error": {"code": "1210", "message": "duration"}}, 400)
    session = FakeSession(bad, Reply({"id": "f1"}))
    provider = providers.FreeProvider("k", session)
    assert provider.submit(providers.ClipRequest("x")) == "f1"
    assert "duration" not in session.calls[1][2]["json"]
    with pytest.raises(providers.ClipError, match="512"):
        provider.submit(providers.ClipRequest("x" * 513))
    assert len(session.calls) == 2


def test_every_template_fits_the_free_limit():
    for index in range(len(prompts.TEMPLATES)):
        text = prompts.build(index, "n" * 90, "", picture=True)
        assert len(text) <= providers.FreeProvider.MAX_PROMPT
