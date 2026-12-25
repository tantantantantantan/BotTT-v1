from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
)

from config.app_info import APP_NAME, APP_VERSION
from license.license_manager import LicenseManager


class LicenseDialog(QDialog):
    """Asks for the customer's email and code when there is no valid license.
    Accepts only after LicenseManager has verified and saved the license."""

    def __init__(self, result, parent=None):
        super().__init__(parent)
        self.result_license = None
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.setMinimumWidth(520)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(10)

        title = QLabel("เปิดใช้งานโปรแกรม")
        title.setObjectName("title")
        root.addWidget(title)

        intro = QLabel("ใส่อีเมลที่แจ้งผู้ขายไว้ และรหัสที่ได้รับ ทำครั้งเดียว")
        root.addWidget(intro)

        self.reason = QLabel()
        self.reason.setObjectName("reason")
        self.reason.setTextFormat(Qt.TextFormat.PlainText)
        self.reason.setWordWrap(True)
        root.addWidget(self.reason)
        # A first start has no license file; that is not an error to report.
        self._show_reason(
            result.message if LicenseManager.license_path().exists() else ""
        )

        self.email = QLineEdit(
            result.customer if "@" in result.customer else ""
        )
        self.email.setPlaceholderText("name@example.com")
        self.code = QPlainTextEdit()
        self.code.setPlaceholderText("วางรหัสที่ขึ้นต้นด้วย TA1-")
        self.code.setFixedHeight(110)
        self.code.setTabChangesFocus(True)
        root.addWidget(QLabel("อีเมล"))
        root.addWidget(self.email)
        root.addWidget(QLabel("รหัส"))
        root.addWidget(self.code)

        row = QHBoxLayout()
        close_button = QPushButton("ปิด")
        close_button.setObjectName("close")
        close_button.setAutoDefault(False)
        close_button.clicked.connect(self.reject)
        self.activate_button = QPushButton("เปิดใช้งาน")
        self.activate_button.setDefault(True)
        self.activate_button.clicked.connect(self.activate)
        row.addWidget(close_button)
        row.addWidget(self.activate_button, 1)
        root.addLayout(row)

        self.setStyleSheet(
            """
            QDialog { background: #111a2e; }
            QLabel, QLineEdit, QPlainTextEdit, QPushButton {
                color: #e2e8f0;
                font-family: "Segoe UI", "Leelawadee UI", "Tahoma";
                font-size: 14px;
            }
            QLabel#title { font-size: 20px; font-weight: 800; }
            QLabel#reason { color: #fca5a5; font-weight: 600; }
            QLineEdit, QPlainTextEdit {
                background: #0a1324;
                border: 1px solid #263552;
                border-radius: 8px;
                min-height: 38px;
                padding: 0 10px;
            }
            QPushButton {
                background: #2563eb;
                border: none;
                border-radius: 8px;
                min-height: 38px;
                padding: 0 16px;
                font-weight: 700;
            }
            QPushButton#close { background: #1e293b; }
            """
        )

    def _show_reason(self, text):
        self.reason.setText(text)
        self.reason.setVisible(bool(text))

    def activate(self):
        result = LicenseManager.activate(
            self.email.text(), self.code.toPlainText()
        )
        if result.valid:
            self.result_license = result
            self.accept()
        else:
            self._show_reason(result.message)
