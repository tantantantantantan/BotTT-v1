"""Re-create the manual screenshots: python manuals/make_shots.py (any OS)."""
import sys
import tempfile
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.modules.setdefault("winreg", types.ModuleType("winreg"))

from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from clip import providers  # noqa: E402
from clip.key_dialog import KeyDialog  # noqa: E402
from clip.secret_store import Settings  # noqa: E402
from clip.window import ClipWindow  # noqa: E402
from config.products import CLIP, TICKET  # noqa: E402
from license.license_manager import LicenseManager, LicenseResult  # noqa: E402
from ui.license_dialog import LicenseDialog  # noqa: E402

app = QApplication([])
app.setStyle("Fusion")
for family in ("Segoe UI", "Tahoma", "Leelawadee UI"):
    QFont.insertSubstitutions(family, ["Loma"])
providers.refresh_prices = lambda *_: False
LicenseManager.license_path = staticmethod(lambda: HERE / "none.json")


def shot(widget, name):
    widget.show()
    app.processEvents()
    widget.grab().save(str(HERE / name))


for product in (CLIP, TICKET):
    dialog = LicenseDialog(LicenseResult(False, ""), product)
    dialog.email.setText("name@example.com")
    dialog.code.setPlainText("TA1-xxxxxxxxxxxxxxxxxxxx")
    shot(dialog, f"activate_{product.key}.png")

folder = Path(tempfile.mkdtemp())
window = ClipWindow(
    LicenseResult(True, "", customer="name@example.com"),
    Settings(folder / "s.json"), folder,
)
providers.OpenRouter.spending = lambda _: (1.85, 3.15)
window.name_edit.setText("vitamin C serum in a glass bottle")
window.detail_edit.setText("orange liquid, light texture, not sticky")
window.settings.set_key("sk-or-example")
window._show_key_state()
window._show_spending("\nเดือนนี้ใช้ไป $1.85  •  วงเงินคีย์เหลือ $3.15")
shot(window, "clip.png")
dialog = KeyDialog(window.settings, window)
shot(dialog, "clip_key.png")
