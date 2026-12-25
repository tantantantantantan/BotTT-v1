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
    assert parse_inputs(" A & B ", MACHINE.lower(), "30", today) == (
        "A & B", MACHINE, "2027-01-23"
    )
    for bad in [("", MACHINE, "30"), ("A", "*", "30"), ("A", MACHINE, "0"),
                ("A", MACHINE, "x")]:
        with pytest.raises(ValueError):
            parse_inputs(*bad, today)


GENERATOR = '''
import argparse, base64, json
from pathlib import Path
from cryptography.hazmat.primitives.serialization import load_pem_private_key
p = argparse.ArgumentParser()
for name in ("customer", "machine", "expire", "output"):
    p.add_argument("--" + name)
a = p.parse_args()
payload = {"product": "TicketAssistantHybrid", "customer": a.customer,
           "machine_id": a.machine, "expire_date": a.expire}
key = load_pem_private_key(Path("private_key.pem").read_bytes(), None)
raw = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                 separators=(",", ":")).encode()
Path(a.output).write_text(json.dumps({"payload": payload,
    "signature": base64.b64encode(key.sign(raw)).decode()}), encoding="utf-8")
'''


@pytest.fixture
def owner(tmp_path, monkeypatch):
    """An owner folder with a throwaway key and a stand-in generator."""
    from cryptography.hazmat.primitives import serialization as ser

    key = ed25519.Ed25519PrivateKey.generate()
    monkeypatch.setattr(lm, "PUBLIC_KEY_B64", base64.b64encode(
        key.public_key().public_bytes_raw()).decode())
    tools = tmp_path / "owner_tools"
    tools.mkdir()
    (tools / "generate_license.py").write_text(GENERATOR, encoding="utf-8")
    (tools / "private_key.pem").write_bytes(key.private_bytes(
        ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()))
    return tmp_path


def test_issue_and_list(owner):
    path, expire = issue_license.issue('คุณ A & "B"', MACHINE, 30, owner)
    (row,) = issue_license.list_issued(owner)
    assert row["path"] == path and row["customer"] == 'คุณ A & "B"'
    assert row["expire"].isoformat() == expire


def test_wrong_key_keeps_the_old_license(owner, monkeypatch):
    path, _ = issue_license.issue("A", MACHINE, 30, owner)
    before = path.read_bytes()
    other = ed25519.Ed25519PrivateKey.generate().public_key()
    monkeypatch.setattr(lm, "PUBLIC_KEY_B64", base64.b64encode(
        other.public_bytes_raw()).decode())
    with pytest.raises(RuntimeError, match="Signature"):
        issue_license.issue("B", MACHINE, 30, owner)
    with pytest.raises(RuntimeError, match="Signature"):
        issue_license.issue("B", MACHINE, 60, owner)
    assert path.read_bytes() == before
    assert len(list((owner / "issued_licenses").iterdir())) == 1


def test_admin_window(owner, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    widgets = pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    import license_admin
    from license_admin import LicenseAdmin

    monkeypatch.setattr(license_admin, "get_machine_id", lambda: "OTHER")
    app = widgets.QApplication.instance() or widgets.QApplication([])
    window = LicenseAdmin(owner)
    window.create()
    assert "ชื่อลูกค้า" in window.message.text()
    window.customer.setText("คุณเอ")
    window.machine.setText(MACHINE.lower())
    window.create()
    assert window.selected()["customer"] == "คุณเอ"
    window.copy_file()
    assert app.clipboard().mimeData().urls()[0].fileName() == "license.json"
    window.renew()
    assert window.machine.text() == MACHINE
    window.search.setText("ไม่มี")
    assert window.table.rowCount() == 0 and window.selected() is None


def test_admin_first_run(owner, tmp_path_factory, monkeypatch):
    """Fresh PC: pick owner_tools, license this PC, copy the customer ZIP."""
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    widgets = pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    import license_admin

    monkeypatch.setattr(license_admin, "get_machine_id", lambda: MACHINE)
    app = widgets.QApplication.instance() or widgets.QApplication([])
    home = tmp_path_factory.mktemp("home")
    window = license_admin.LicenseAdmin(home)
    assert not window.create_button.isEnabled()
    window.import_tools(home)
    assert not window.create_button.isEnabled()
    window.import_tools(owner / "owner_tools")
    assert window.create_button.isEnabled()

    window.customer.setText("Me")
    window.machine.setText(MACHINE)
    window.create()
    assert (home / "license.json").exists()

    window.copy_program()
    assert "build_release" in window.message.text()
    (home / "release").mkdir()
    name = f"TicketAssistant_v{license_admin.APP_VERSION}.zip"
    (home / "release" / name).write_bytes(b"zip")
    window.copy_program()
    assert app.clipboard().mimeData().urls()[0].fileName() == name
