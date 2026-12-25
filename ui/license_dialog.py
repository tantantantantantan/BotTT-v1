from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

from config.app_info import APP_NAME, APP_VERSION


class LicenseDialog(QDialog):
    """Shown when there is no valid license: lets a customer copy the
    Machine ID to send to the seller. It only informs; it never lets the
    program continue without a valid license."""

    def __init__(self, result, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.setMinimumWidth(480)

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(12)

        title = QLabel("ยังเปิดใช้งานไม่ได้")
        title.setObjectName("title")
        root.addWidget(title)

        reason = QLabel(result.message)
        reason.setObjectName("reason")
        reason.setTextFormat(Qt.TextFormat.PlainText)
        reason.setWordWrap(True)
        root.addWidget(reason)

        help_label = QLabel(
            "1. กดคัดลอก Machine ID แล้วส่งให้ผู้ขาย\n"
            "2. นำไฟล์ license.json ที่ได้รับไปวางไว้ข้างไฟล์โปรแกรม\n"
            "3. เปิดโปรแกรมใหม่อีกครั้ง"
        )
        root.addWidget(help_label)

        row = QHBoxLayout()
        self.machine_id = QLineEdit(result.machine_id)
        self.machine_id.setReadOnly(True)
        self.copy_button = QPushButton("คัดลอก Machine ID")
        self.copy_button.clicked.connect(self.copy_machine_id)
        row.addWidget(self.machine_id, 1)
        row.addWidget(self.copy_button)
        root.addLayout(row)

        close_button = QPushButton("ปิด")
        close_button.setObjectName("close")
        close_button.clicked.connect(self.reject)
        root.addWidget(close_button, 0, Qt.AlignmentFlag.AlignRight)

        self.setStyleSheet(
            """
            QDialog { background: #111a2e; }
            QLabel, QLineEdit, QPushButton {
                color: #e2e8f0;
                font-family: "Segoe UI", "Leelawadee UI", "Tahoma";
                font-size: 14px;
            }
            QLabel#title { font-size: 20px; font-weight: 800; }
            QLabel#reason { color: #fca5a5; font-weight: 600; }
            QLineEdit {
                background: #0a1324;
                border: 1px solid #263552;
                border-radius: 8px;
                min-height: 38px;
                padding: 0 12px;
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

    def copy_machine_id(self):
        QApplication.clipboard().setText(self.machine_id.text())
        self.copy_button.setText("คัดลอกแล้ว")
