import base64
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from .machine_id import get_machine_id
from .public_key import PUBLIC_KEY_B64


@dataclass
class LicenseResult:
    valid: bool
    message: str
    customer: str = ""
    machine_id: str = ""
    expire_date: str = ""
    days_left: int = 0
    is_test: bool = False
    is_lifetime: bool = False


class LicenseManager:
    # Each program calls use_product() at start; ticket is the default.
    PRODUCT = "TicketAssistantHybrid"
    LICENSE_FILE = "license.json"
    # Expire date used for licenses sold outright.
    LIFETIME = date(2099, 12, 31)
    CODE_PREFIX = "TA1-"

    @classmethod
    def use_product(cls, product):
        cls.PRODUCT = product.id
        cls.LICENSE_FILE = product.license_file

    @staticmethod
    def encode_code(document):
        """Pack a license document into one line a customer can paste."""
        raw = base64.b64decode(document["signature"])
        raw += LicenseManager._canonical_payload(document["payload"])
        return LicenseManager.CODE_PREFIX + (
            base64.urlsafe_b64encode(raw).decode().rstrip("=")
        )

    @staticmethod
    def decode_code(text):
        """Read a code back. Accepts the whole chat message around it, as
        long as the code comes last; line breaks inside it are ignored."""
        _, found, code = str(text).rpartition(LicenseManager.CODE_PREFIX)
        if not found:
            raise ValueError("no code")
        code = "".join(code.split())
        if not re.fullmatch(r"[A-Za-z0-9_-]+", code):
            raise ValueError("bad code")
        raw = base64.urlsafe_b64decode(code + "=" * (-len(code) % 4))
        return {
            "payload": json.loads(raw[64:].decode("utf-8")),
            "signature": base64.b64encode(raw[:64]).decode(),
        }

    @staticmethod
    def activate(email, code):
        """Check email + code, then save them as license.json."""
        try:
            document = LicenseManager.decode_code(code)
            customer = str(document["payload"]["customer"])
        except Exception:
            return LicenseResult(
                False, "รหัสไม่ถูกต้อง กรุณาคัดลอกรหัสมาให้ครบ"
            )

        result = LicenseManager.check_document(document)
        if not result.valid:
            return result

        if customer.strip().casefold() != email.strip().casefold():
            return LicenseResult(False, "อีเมลไม่ตรงกับรหัสนี้")

        try:
            LicenseManager.license_path().write_text(
                json.dumps(document, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except OSError:
            return LicenseResult(
                False,
                "บันทึก License ไม่ได้ กรุณาย้ายโปรแกรมไปไว้ในโฟลเดอร์ปกติ "
                "เช่น Desktop แล้วลองใหม่",
            )
        return result

    @staticmethod
    def app_dir():
        # PyInstaller one-file: license.json should sit beside the EXE.
        if getattr(sys, "frozen", False):
            return Path(sys.executable).resolve().parent
        return Path(__file__).resolve().parent.parent

    @staticmethod
    def license_path():
        return LicenseManager.app_dir() / LicenseManager.LICENSE_FILE

    @staticmethod
    def state_path():
        base = Path(
            os.environ.get(
                "LOCALAPPDATA",
                str(Path.home()),
            )
        )

        folder = base / LicenseManager.PRODUCT
        folder.mkdir(parents=True, exist_ok=True)

        return folder / ".license_state.json"

    @staticmethod
    def _canonical_payload(payload):
        return json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")

    @staticmethod
    def _verify_signature(payload, signature_b64):
        public_key = Ed25519PublicKey.from_public_bytes(
            base64.b64decode(PUBLIC_KEY_B64)
        )

        public_key.verify(
            base64.b64decode(signature_b64),
            LicenseManager._canonical_payload(payload),
        )

    @staticmethod
    def _read_last_run():
        path = LicenseManager.state_path()

        if not path.exists():
            return None

        try:
            data = json.loads(
                path.read_text(encoding="utf-8")
            )
            value = data.get("last_run_date")

            if value:
                return date.fromisoformat(value)
        except Exception:
            pass

        return None

    @staticmethod
    def _write_last_run(today):
        try:
            LicenseManager.state_path().write_text(
                json.dumps(
                    {
                        "last_run_date": today.isoformat(),
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )
        except Exception:
            # State protection is best-effort.
            pass

    @staticmethod
    def validate():
        machine = get_machine_id()
        license_path = LicenseManager.license_path()

        if not license_path.exists():
            return LicenseResult(
                False,
                "ยังไม่ได้เปิดใช้งาน",
                machine_id=machine,
            )

        try:
            document = json.loads(
                license_path.read_text(
                    encoding="utf-8"
                )
            )
        except Exception:
            return LicenseResult(
                False,
                "รูปแบบ License ไม่ถูกต้อง",
                machine_id=machine,
            )

        return LicenseManager.check_document(document, machine)

    @staticmethod
    def check_document(document, machine=None):
        machine = machine or get_machine_id()

        try:
            payload = document["payload"]
            signature = document["signature"]

        except Exception:
            return LicenseResult(
                False,
                "รูปแบบ License ไม่ถูกต้อง",
                machine_id=machine,
            )

        try:
            LicenseManager._verify_signature(
                payload,
                signature,
            )
        except Exception:
            return LicenseResult(
                False,
                "License ถูกแก้ไขหรือ Signature ไม่ถูกต้อง",
                machine_id=machine,
            )

        if payload.get("product") != LicenseManager.PRODUCT:
            return LicenseResult(
                False,
                "รหัสนี้เป็นของโปรแกรมอื่น",
                machine_id=machine,
            )

        licensed_machine = str(
            payload.get("machine_id", "")
        ).strip()

        if (
            licensed_machine
            and licensed_machine != "*"
            and licensed_machine.upper() != machine.upper()
        ):
            return LicenseResult(
                False,
                "License นี้ใช้กับเครื่องอื่น",
                customer=str(payload.get("customer", "")),
                machine_id=machine,
                expire_date=str(payload.get("expire_date", "")),
            )

        try:
            expiry = date.fromisoformat(
                str(payload["expire_date"])
            )
        except Exception:
            return LicenseResult(
                False,
                "Expire Date ใน License ไม่ถูกต้อง",
                customer=str(payload.get("customer", "")),
                machine_id=machine,
            )

        today = date.today()

        # Offline rollback detection:
        # If the machine date moves backwards after successful use, block.
        # A license sold outright has no end date to protect.
        lifetime = expiry >= LicenseManager.LIFETIME
        last_run = LicenseManager._read_last_run()

        if not lifetime and last_run and today < last_run:
            return LicenseResult(
                False,
                "ตรวจพบวันที่เครื่องถูกย้อนกลับ (Clock Rollback)",
                customer=str(payload.get("customer", "")),
                machine_id=machine,
                expire_date=expiry.isoformat(),
            )

        # Valid through the expire date, expires the following day.
        if today > expiry:
            return LicenseResult(
                False,
                f"License หมดอายุแล้ว ({expiry.strftime('%d/%m/%Y')})",
                customer=str(payload.get("customer", "")),
                machine_id=machine,
                expire_date=expiry.isoformat(),
                days_left=0,
            )

        LicenseManager._write_last_run(today)

        days_left = (expiry - today).days

        return LicenseResult(
            True,
            "License Active",
            customer=str(payload.get("customer", "")),
            machine_id=machine,
            expire_date=expiry.isoformat(),
            days_left=days_left,
            # Customer licenses are bound to a machine or to an email.
            is_test=(
                licensed_machine in ("", "*")
                and "@" not in str(payload.get("customer", ""))
            ),
            is_lifetime=lifetime,
        )
