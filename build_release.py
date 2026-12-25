"""Build the customer ZIP of every program (run through build_release.bat).

Each ZIP holds only the program and its manuals: never a license, a key or
the seller's window.
"""
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import owner_key
from config.products import PRODUCTS

ROOT = Path(__file__).resolve().parent
EXTRA = {"ticket": ["run_chrome.bat"]}
# Named one by one: an update unpacked over an older folder leaves old PDFs.
MANUALS = {
    "ticket": ["1-คู่มือติดตั้ง.pdf", "2-คู่มือใช้งาน.pdf"],
    "clip": [
        "1-คู่มือติดตั้ง.pdf", "2-คู่มือใช้งาน.pdf", "3-คู่มือขอ API Key.pdf",
    ],
}


def pack(product, exe, root=ROOT):
    files = [exe] + [root / name for name in EXTRA.get(product.key, [])]
    manuals = [
        root / "customer" / product.key / name for name in MANUALS[product.key]
    ]
    folder = f"{product.exe}_v{product.version}"
    target = root / "release" / product.zip_name
    target.parent.mkdir(exist_ok=True)
    draft = target.with_suffix(".new")
    with zipfile.ZipFile(draft, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in files + manuals:
            archive.write(path, f"{folder}/{path.name}")
    draft.replace(target)
    return target


def main():
    if owner_key.status(ROOT) != "ready":
        print("ERROR: set up the signing key first (run SETUP.bat)")
        return 1
    dist = ROOT / "build" / "release_dist"
    shutil.rmtree(dist, ignore_errors=True)
    for product in PRODUCTS:
        print(f"--- Building {product.name} {product.version}", flush=True)
        code = subprocess.call([
            sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
            "--distpath", str(dist), f"{product.exe}_release.spec",
        ], cwd=ROOT)
        exe = dist / f"{product.exe}.exe"
        if code or not exe.exists():
            print(f"ERROR: {product.name} was not built")
            return 1
        print(f"OK: {pack(product, exe)}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
