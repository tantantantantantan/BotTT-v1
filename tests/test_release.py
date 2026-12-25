"""Licensing behaviour customers see, using a throwaway signing key."""
import base64
import json
import sys
import types
from datetime import date, timedelta

import pytest

sys.modules.setdefault("winreg", types.ModuleType("winreg"))
ed25519 = pytest.importorskip(
    "cryptography.hazmat.primitives.asymmetric.ed25519"
)

import issue_license  # noqa: E402
import owner_key  # noqa: E402
from config.products import CLIP, PRODUCTS, TICKET  # noqa: E402
from issue_license import parse_inputs  # noqa: E402
from license import license_manager as lm  # noqa: E402

MACHINE = "8A21-F392-17BC-CC11"


@pytest.fixture
def issue(tmp_path, monkeypatch):
    key = ed25519.Ed25519PrivateKey.generate()
    public = base64.b64encode(key.public_key().public_bytes_raw()).decode()
    monkeypatch.setattr(lm, "PUBLIC_KEY_B64", public)
    monkeypatch.setattr(lm, "get_machine_id", lambda: MACHINE)
    path = tmp_path / "license.json"
    monkeypatch.setattr(lm.LicenseManager, "license_path", lambda: path)
    monkeypatch.setattr(
        lm.LicenseManager, "state_path", lambda: tmp_path / "state.json"
    )

    def write(machine=MACHINE, days=30, tamper=None):
        payload = {
            "product": lm.LicenseManager.PRODUCT,
            "customer": "Somchai",
            "machine_id": machine,
            "expire_date": (date.today() + timedelta(days=days)).isoformat(),
        }
        signature = key.sign(lm.LicenseManager._canonical_payload(payload))
        payload.update(tamper or {})
        path.write_text(json.dumps({
            "payload": payload,
            "signature": base64.b64encode(signature).decode(),
        }), encoding="utf-8")
        return lm.LicenseManager.validate()

    return write


def test_customer_license(issue):
    result = issue()
    assert result.valid and not result.is_test and result.days_left == 30


def test_wildcard_license_is_marked_test(issue):
    result = issue(machine="*")
    assert result.valid and result.is_test


@pytest.mark.parametrize("kwargs", [
    {"machine": "0000-0000-0000-0000"},
    {"days": -1},
    {"tamper": {"expire_date": "2099-01-01"}},
])
def test_bad_license_is_rejected(issue, kwargs):
    assert not issue(**kwargs).valid


def test_missing_license_is_rejected(issue):
    assert not lm.LicenseManager.validate().valid


def test_issue_inputs():
    today = date(2026, 12, 25)
    assert parse_inputs(" A@B.com ", 30, today) == ("a@b.com", "2027-01-23")
    assert parse_inputs("a@b.com", None) == ("a@b.com", "2099-12-31")
    for bad in [("", 30), ("name", 30), ("a@b", 30), ("a b@c.com", 30),
                ("a@b.com", 0)]:
        with pytest.raises(ValueError):
            parse_inputs(*bad)


@pytest.fixture
def owner(tmp_path, monkeypatch):
    """A fresh owner folder with its own new key."""
    monkeypatch.setattr(lm, "PUBLIC_KEY_B64", "")
    assert owner_key.create(tmp_path)
    assert owner_key.status(tmp_path) == "ready"
    return tmp_path


EMAIL = "somchai+1@example.com"


@pytest.fixture
def customer_pc(tmp_path_factory, monkeypatch):
    home = tmp_path_factory.mktemp("customer")
    monkeypatch.setattr(lm, "get_machine_id", lambda: MACHINE)
    monkeypatch.setattr(
        lm.LicenseManager, "license_path", lambda: home / "license.json"
    )
    monkeypatch.setattr(
        lm.LicenseManager, "state_path", lambda: home / "state.json"
    )
    return home


def test_code_activates_with_the_email(owner, customer_pc):
    issue_license.issue(TICKET, EMAIL, None, owner)
    (row,) = issue_license.list_issued(owner)
    code = row["code"]
    activate = lm.LicenseManager.activate

    assert not activate("other@example.com", code).valid
    assert not activate(EMAIL, "").valid
    assert not activate(EMAIL, code[:-3]).valid
    changed = code[:-6] + ("A" if code[-6] != "A" else "B") + code[-5:]
    assert not activate(EMAIL, changed).valid
    assert not (customer_pc / "license.json").exists()

    # Pasted as a whole chat message, with the code wrapped by the app.
    wrapped = "hello\n" + code[:80] + "\n " + code[80:] + "\n"
    assert activate(EMAIL.upper(), wrapped).valid
    result = lm.LicenseManager.validate()
    assert result.valid and result.is_lifetime and not result.is_test

    # Sold outright: a wrong PC clock must not lock the customer out.
    (customer_pc / "state.json").write_text('{"last_run_date": "2098-01-01"}')
    assert lm.LicenseManager.validate().valid


def test_timed_code_keeps_expiry_and_rollback_checks(owner, customer_pc):
    issue_license.issue(TICKET, EMAIL, 30, owner)
    (row,) = issue_license.list_issued(owner)
    result = lm.LicenseManager.activate(EMAIL, row["code"])
    assert result.valid and not result.is_lifetime and result.days_left == 29
    (customer_pc / "state.json").write_text('{"last_run_date": "2098-01-01"}')
    assert not lm.LicenseManager.validate().valid


def test_wrong_key_keeps_the_old_license(owner, monkeypatch):
    path, _ = issue_license.issue(TICKET, EMAIL, 30, owner)
    before = path.read_bytes()
    other = ed25519.Ed25519PrivateKey.generate().public_key()
    monkeypatch.setattr(lm, "PUBLIC_KEY_B64", base64.b64encode(
        other.public_bytes_raw()).decode())
    for days in (30, None):
        with pytest.raises(RuntimeError, match="SETUP"):
            issue_license.issue(TICKET, EMAIL, days, owner)
    assert path.read_bytes() == before
    assert len(list((owner / "issued_licenses").iterdir())) == 1


def test_key_is_never_overwritten_and_syncs_programs(owner, monkeypatch):
    before = owner_key.key_path(owner).read_bytes()
    with pytest.raises(FileExistsError):
        owner_key.create(owner)
    with pytest.raises(FileExistsError):
        owner_key.import_key(owner, owner_key.key_path(owner))
    assert owner_key.key_path(owner).read_bytes() == before

    # A newer download brings another public key: use() repairs it.
    monkeypatch.setattr(lm, "PUBLIC_KEY_B64", "old")
    assert owner_key.status(owner) == "mismatch"
    assert owner_key.use(owner)
    assert owner_key.status(owner) == "ready"
    assert lm.PUBLIC_KEY_B64 in (
        owner / "license" / "public_key.py"
    ).read_text(encoding="utf-8")


def test_code_only_opens_the_program_that_was_bought(
    owner, customer_pc, monkeypatch
):
    monkeypatch.setattr(lm.LicenseManager, "PRODUCT", TICKET.id)
    monkeypatch.setattr(lm.LicenseManager, "LICENSE_FILE", "license.json")
    for bought in PRODUCTS:
        issue_license.issue(bought, EMAIL, None, owner)
    codes = {
        row["product"]: row["code"] for row in issue_license.list_issued(owner)
    }
    assert len(codes) == len(PRODUCTS)
    for program in PRODUCTS:
        lm.LicenseManager.use_product(program)
        for bought, code in codes.items():
            result = lm.LicenseManager.activate(EMAIL, code)
            assert result.valid == (program is bought)


def test_sell_to_a_customer_through_both_windows(
    owner, customer_pc, monkeypatch
):
    """Fresh owner PC -> issue -> paste the copied message on the customer PC."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    widgets = pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    import license_admin
    from ui.license_dialog import LicenseDialog

    monkeypatch.setattr(lm.LicenseManager, "PRODUCT", CLIP.id)
    app = widgets.QApplication.instance() or widgets.QApplication([])
    window = license_admin.LicenseAdmin(owner / "empty")
    assert not window.create_button.isEnabled()

    window = license_admin.LicenseAdmin(owner)
    window.email.setText(EMAIL)
    window.create()
    assert "เลือกโปรแกรม" in window.message.text()
    window.select_product(CLIP)
    window.email.setText("bad")
    window.create()
    assert "อีเมล" in window.message.text()
    window.email.setText(EMAIL)
    window.create()
    assert window.selected()["product"] is CLIP
    message = app.clipboard().text()
    assert CLIP.name in message

    dialog = LicenseDialog(lm.LicenseManager.validate(), CLIP)
    dialog.email.setText(EMAIL)
    dialog.code.setPlainText("TA1-xxx")
    dialog.activate()
    assert dialog.result_license is None and dialog.reason.text()
    dialog.code.setPlainText(message)
    dialog.activate()
    assert dialog.result_license.valid

    window.select_product(TICKET)
    window.renew()
    assert window.product() is CLIP and window.email.text() == EMAIL
    window.copy_program()
    assert "SETUP" in window.message.text()
    (owner / "release").mkdir()
    for product in PRODUCTS:
        (owner / "release" / product.zip_name).write_bytes(b"zip")
        window.select_product(product)
        window.copy_program()
        url = app.clipboard().mimeData().urls()[0]
        assert url.fileName() == product.zip_name
    window.search.setText("nobody")
    assert window.table.rowCount() == 0 and window.selected() is None


def test_customer_zip_holds_only_program_and_manuals(tmp_path):
    import shutil
    import zipfile
    from pathlib import Path

    import build_release

    repo = Path(build_release.__file__).parent
    shutil.copytree(repo / "customer", tmp_path / "customer")
    shutil.copy(repo / "run_chrome.bat", tmp_path)
    for product in PRODUCTS:
        assert (repo / f"{product.exe}_release.spec").exists()
        exe = tmp_path / f"{product.exe}.exe"
        exe.write_bytes(b"exe")
        target = build_release.pack(product, exe, tmp_path)
        names = {Path(n).name for n in zipfile.ZipFile(target).namelist()}
        assert names == {
            exe.name, "1-คู่มือติดตั้ง.pdf", "2-คู่มือใช้งาน.pdf",
            *([
                "3-คู่มือขอ API Key ตัวฟรี.pdf",
                "4-คู่มือขอ API Key จาก Google.pdf",
            ] if product is CLIP else []),
            *build_release.EXTRA.get(product.key, []),
        }


def test_setup_asks_for_the_key(owner, tmp_path_factory):
    def answers(*texts):
        texts = iter(texts)
        return lambda _: next(texts)

    fresh = tmp_path_factory.mktemp("fresh")
    owner_key.setup(fresh, answers("", "2", "missing.pem", "1"))
    assert owner_key.status(fresh) == "ready"
    owner_key.setup(fresh, answers())  # already done: no question

    other = tmp_path_factory.mktemp("other")
    old = owner_key.key_path(owner)
    owner_key.setup(other, answers("2", f'"{old}"'))
    assert owner_key.key_path(other).read_bytes() == old.read_bytes()
    assert owner_key.status(other) == "ready"
