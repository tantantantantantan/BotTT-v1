"""Owner helper: check the inputs, then call owner_tools/generate_license.py.

Contains no key and signs nothing itself. Used by license_admin.py.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

from license.license_manager import LicenseManager

ROOT = Path(__file__).resolve().parent
EMAIL_RE = re.compile(r"[^@\s]+@[^@\s.]+(\.[^@\s.]+)+")
# Licenses follow the customer's email, so they are not tied to a computer.
ANY_MACHINE = "*"


def parse_inputs(email, days, today=None):
    """days=None means sold outright. Returns (email, expire date)."""
    email = email.strip().lower()
    if not EMAIL_RE.fullmatch(email):
        raise ValueError("Email is not valid")
    if days is None:
        return email, LicenseManager.LIFETIME.isoformat()
    if not 1 <= int(days) <= 9999:
        raise ValueError("Days must be from 1 to 9999")
    # A license is valid through its expire date, so today counts as day 1.
    expire = (today or date.today()) + timedelta(days=int(days) - 1)
    return email, expire.isoformat()


def verify(path, email, expire):
    """Read the license back and check it the way the customer's program will."""
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    payload = document["payload"]
    try:
        LicenseManager._verify_signature(payload, document["signature"])
    except Exception:
        raise RuntimeError(
            "Signature does not match license/public_key.py. "
            "Is owner_tools/private_key.pem the right key?"
        )
    expected = {
        "product": LicenseManager.PRODUCT,
        "customer": email,
        "machine_id": ANY_MACHINE,
        "expire_date": expire,
    }
    for name, value in expected.items():
        if payload.get(name) != value:
            raise RuntimeError(f"License has a wrong {name}")


def folder_name(email, expire):
    """Readable and safe on Windows; the hash keeps similar emails apart."""
    safe = re.sub(r"[^A-Za-z0-9.-]", "_", email)[:60]
    digest = hashlib.sha256(email.encode("utf-8")).hexdigest()[:8]
    return f"{safe}_{digest}_{expire}"


def issue(email, days=None, root=ROOT):
    """Create and verify one license. Returns (path, expire date)."""
    email, expire = parse_inputs(email, days)
    tools = Path(root) / "owner_tools"
    for name in ("private_key.pem", "generate_license.py"):
        if not (tools / name).exists():
            raise RuntimeError(f"owner_tools/{name} not found")

    folder = Path(root) / "issued_licenses" / folder_name(email, expire)
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / "license.json"
    # Build in a temporary name: a failure never damages an issued license.
    draft = folder / "license.new.json"
    draft.unlink(missing_ok=True)
    try:
        done = subprocess.run(
            [
                sys.executable, "generate_license.py",
                "--customer", email,
                "--machine", ANY_MACHINE,
                "--expire", expire,
                "--output", str(draft),
            ],
            cwd=tools,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if done.returncode or not draft.exists():
            detail = (done.stderr or done.stdout).strip()[-600:]
            raise RuntimeError(f"generate_license.py failed\n{detail}")
        verify(draft, email, expire)
        os.replace(draft, output)
    finally:
        draft.unlink(missing_ok=True)
        if not any(folder.iterdir()):
            folder.rmdir()
    return output, expire


def list_issued(root=ROOT):
    """Issued licenses, soonest expiry first. Unreadable files are skipped."""
    rows = []
    for path in (Path(root) / "issued_licenses").glob("*/license.json"):
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
            payload = document["payload"]
            rows.append({
                "customer": str(payload["customer"]),
                "expire": date.fromisoformat(payload["expire_date"]),
                "path": path,
                "code": LicenseManager.encode_code(document),
            })
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return sorted(rows, key=lambda row: row["expire"])
