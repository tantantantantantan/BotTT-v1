import sys

from PySide6.QtCore import QLocale, QTimer
from PySide6.QtWidgets import QApplication

from clip.window import ClipWindow
from config.products import CLIP
from license.license_manager import LicenseManager
from ui.license_dialog import LicenseDialog


def main():
    QLocale.setDefault(
        QLocale(QLocale.Language.English, QLocale.Country.UnitedStates)
    )
    app = QApplication(sys.argv)
    app.setStyle("Fusion")  # the same clean look on every Windows version
    LicenseManager.use_product(CLIP)
    result = LicenseManager.validate()
    if not result.valid:
        dialog = LicenseDialog(result, CLIP)
        if not dialog.exec():
            return 1
        result = dialog.result_license
    window = ClipWindow(result)
    window.show()
    QTimer.singleShot(0, window.ask_missing_key)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
