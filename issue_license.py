"""Owner helper: create, check and list customer licenses.

Contains no key; it signs with owner_tools/private_key.pem on the owner's PC.
"""
import hashlib
import json
import os
import re
from datetime import date, timedelta
from pathlib import Path

import owner_key
from config.products import by_id
from license.license_manager import LicenseManager

ROOT = Path(__file__).resolve().parent
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s.]+(\.[^@\s.]+)+")
# Licenses follow the customer's email, so they are not tied to a computer.
ANY_MACHINE = "*"


def parse_inputs(email, days, today=None):
    """days=None means sold outright. Returns (email, expire date)."""
    email = email.strip().lower()
    if not EMAIL_RE.fullmatch(email):
        raise ValueError("กรุณาใส่อีเมลลูกค้าให้ถูกต้อง เช่น name@example.com")
    if days is None:
        return email, LicenseManager.LIFETIME.isoformat()
    if not 1 <= int(days) <= 9999:
        raise ValueError("จำนวนวันต้องอยู่ระหว่าง 1 ถึง 9999")
    # A license is valid through its expire date, so today counts as day 1.
    expire = (today or date.today()) + timedelta(days=int(days) - 1)
    return email, expire.isoformat()


def folder_name(product, email, expire):
    """Readable and safe on Windows; the hash keeps similar emails apart."""
    safe = re.sub(r"[^A-Za-z0-9.-]", "_", email)[:60]
    digest = hashlib.sha256(email.encode("utf-8")).hexdigest()[:8]
    return f"{product.key}_{safe}_{digest}_{expire}"


def issue(product, email, days=None, root=ROOT):
    """Create one license for one program. Returns (path, expire date)."""
    email, expire = parse_inputs(email, days)
    payload = {
        "product": product.id,
        "customer": email,
        "machine_id": ANY_MACHINE,
        "expire_date": expire,
    }
    document = {"payload": payload, "signature": owner_key.sign(root, payload)}
    try:
        LicenseManager._verify_signature(payload, document["signature"])
    except Exception:
        raise RuntimeError("คีย์ไม่ตรงกับโปรแกรมที่ขาย กรุณารัน SETUP.bat ใหม่")

    folder = (
        Path(root) / "issued_licenses" / folder_name(product, email, expire)
    )
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / "license.json"
    draft = folder / "license.new.json"
    draft.write_text(
        json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    os.replace(draft, output)
    return output, expire


def list_issued(root=ROOT):
    """Issued licenses, newest first. Unreadable files are skipped."""
    rows = []
    for path in (Path(root) / "issued_licenses").glob("*/license.json"):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
            payload = document["payload"]
            rows.append({
                "product": by_id(payload["product"]),
                "customer": str(payload["customer"]),
                "expire": date.fromisoformat(payload["expire_date"]),
                "path": path,
                "code": LicenseManager.encode_code(document),
                "issued": path.stat().st_mtime,
            })
        except (OSError, ValueError, KeyError, TypeError):
            continue
    rows = [row for row in rows if row["product"]]
    return sorted(rows, key=lambda row: row["issued"], reverse=True)
