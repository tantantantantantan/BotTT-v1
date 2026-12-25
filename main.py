import sys

from PySide6.QtCore import QLocale
from PySide6.QtWidgets import QApplication

from config.products import TICKET
from license.license_manager import LicenseManager
from ui.license_dialog import LicenseDialog
from ui.main_window import MainWindow


def main():
    QLocale.setDefault(
        QLocale(
            QLocale.Language.English,
            QLocale.Country.UnitedStates,
        )
    )

    app = QApplication(sys.argv)

    LicenseManager.use_product(TICKET)
    result = LicenseManager.validate()

    if not result.valid:
        dialog = LicenseDialog(result, TICKET)
        if not dialog.exec():
            return 1
        result = dialog.result_license

    window = MainWindow(result)
    window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
