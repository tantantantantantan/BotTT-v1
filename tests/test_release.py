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
