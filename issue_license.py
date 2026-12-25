"""Owner helper: check the inputs, then call owner_tools/generate_license.py.

Contains no key and signs nothing itself. Values come from environment
variables set by make_customer_license.bat (or from license_admin.py), so names
with quotes or & are safe.
"""
import json
import os
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MACHINE_RE = re.compile(r"[0-9A-F]{4}(-[0-9A-F]{4}){3}")


def parse_inputs(customer, machine, days, today=None):
    customer = customer.strip()
    machine = machine.strip().upper()
    if not customer:
        raise ValueError("Customer name is empty")
    # "*" would work on every computer, so it is never issued to customers.
    if not MACHINE_RE.fullmatch(machine):
        raise ValueError("Machine ID must look like 8A21-F392-17BC-CC11")
    if not re.fullmatch(r"[0-9]{1,4}", days.strip()) or int(days) < 1:
        raise ValueError("Days must be a whole number from 1 to 9999")
    # A license is valid through its expire date, so today counts as day 1.
    expire = (today or date.today()) + timedelta(days=int(days) - 1)
    return customer, machine, expire.isoformat()


def verify(path, customer, machine, expire):
    """Read the license back and check it the way the customer's program will."""
    from license.license_manager import LicenseManager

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
        "customer": customer,
        "machine_id": machine,
        "expire_date": expire,
    }
    for name, value in expected.items():
        if payload.get(name) != value:
            raise RuntimeError(f"License has a wrong {name}")


def issue(customer, machine, days, root=ROOT):
    """Create and verify one license. Returns (path, expire date)."""
    customer, machine, expire = parse_inputs(customer, machine, str(days))
    tools = Path(root) / "owner_tools"
    for name in ("private_key.pem", "generate_license.py"):
        if not (tools / name).exists():
            raise RuntimeError(f"owner_tools/{name} not found")

    folder = Path(root) / "issued_licenses" / f"{machine}_{expire}"
    folder.mkdir(parents=True, exist_ok=True)
    output = folder / "license.json"
    # Build in a temporary name: a failure never damages an issued license.
    draft = folder / "license.new.json"
    draft.unlink(missing_ok=True)
    try:
        done = subprocess.run(
            [
                sys.executable, "generate_license.py",
                "--customer", customer,
                "--machine", machine,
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
        verify(draft, customer, machine, expire)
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
            payload = json.loads(path.read_text(encoding="utf-8"))["payload"]
            rows.append({
                "customer": str(payload["customer"]),
                "machine": str(payload["machine_id"]),
                "expire": date.fromisoformat(payload["expire_date"]),
                "path": path,
            })
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return sorted(rows, key=lambda row: row["expire"])


def main():
    env = os.environ
    try:
        output, expire = issue(
            env.get("TA_CUSTOMER", ""),
            env.get("TA_MACHINE", ""),
            env.get("TA_DAYS", ""),
        )
    except (ValueError, RuntimeError) as ex:
        print(f"ERROR: {ex}")
        return 1
    print(f"LICENSE OK - valid through {expire}\nSend this file: {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
