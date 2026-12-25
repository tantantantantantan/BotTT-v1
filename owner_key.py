"""Owner-only: the signing key in owner_tools/private_key.pem.

The matching public key is written to license/public_key.py, which is built
into every program sold. If it changes, the programs must be built again.
"""
import base64
import os
from pathlib import Path

from cryptography.hazmat.primitives import serialization as ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
)

from license import license_manager

KEY_NAME = "private_key.pem"


def key_path(root):
    return Path(root) / "owner_tools" / KEY_NAME


def load(path):
    try:
        key = ser.load_pem_private_key(Path(path).read_bytes(), password=None)
    except Exception:
        raise RuntimeError("อ่านไฟล์ private_key.pem ไม่ได้")
    if not isinstance(key, Ed25519PrivateKey):
        raise RuntimeError("private_key.pem ไม่ใช่คีย์ของโปรแกรมนี้")
    return key


def public_b64(key):
    raw = key.public_key().public_bytes(
        ser.Encoding.Raw, ser.PublicFormat.Raw
    )
    return base64.b64encode(raw).decode()


def status(root):
    """'missing', 'mismatch' (programs carry another public key) or 'ready'."""
    path = key_path(root)
    if not path.is_file():
        return "missing"
    same = public_b64(load(path)) == license_manager.PUBLIC_KEY_B64
    return "ready" if same else "mismatch"


def use(root):
    """Make the programs trust the key. True if they need a rebuild."""
    public = public_b64(load(key_path(root)))
    if public == license_manager.PUBLIC_KEY_B64:
        return False
    target = Path(root) / "license" / "public_key.py"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(f'PUBLIC_KEY_B64 = "{public}"\n', encoding="utf-8")
    license_manager.PUBLIC_KEY_B64 = public
    return True


def _save(root, data):
    """Write the key once; an existing key is never overwritten."""
    path = key_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def import_key(root, source):
    load(source)
    _save(root, Path(source).read_bytes())
    return use(root)


def create(root):
    key = Ed25519PrivateKey.generate()
    _save(root, key.private_bytes(
        ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()
    ))
    return use(root)


def sign(root, payload):
    raw = license_manager.LicenseManager._canonical_payload(payload)
    return base64.b64encode(load(key_path(root)).sign(raw)).decode()
