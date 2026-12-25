"""Owner helper: check the inputs, then call owner_tools/generate_license.py.

Contains no key and signs nothing itself. Values come from environment
variables set by make_customer_license.bat, so names with quotes or & are safe.
"""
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


def main():
    env = os.environ
    try:
        customer, machine, expire = parse_inputs(
            env.get("TA_CUSTOMER", ""),
            env.get("TA_MACHINE", ""),
            env.get("TA_DAYS", ""),
        )
    except ValueError as ex:
        print(f"ERROR: {ex}")
        return 1

    output = ROOT / "issued_licenses" / f"{machine}_{expire}" / "license.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    code = subprocess.call(
        [
            sys.executable, "generate_license.py",
            "--customer", customer,
            "--machine", machine,
            "--expire", expire,
            "--output", str(output),
        ],
        cwd=ROOT / "owner_tools",
    )
    if code or not output.exists():
        print("ERROR: generate_license.py did not create a license")
        return 1
    print(f"LICENSE OK - valid through {expire}\nSend this file: {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
