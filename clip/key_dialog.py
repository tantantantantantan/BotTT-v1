from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
)

KEYS_PAGE = "https://openrouter.ai/settings/keys"
CREDITS_PAGE = "https://openrouter.ai/settings/credits"


class KeyDialog(QDialog):
    """Add, change or delete the OpenRouter key; closing changes nothing."""

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.setWindowTitle("OpenRouter API Key")
        self.setMinimumWidth(560)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        title = QLabel("OpenRouter API Key")
        title.setObjectName("title")
        root.addWidget(title)
        steps = QLabel(
            "1. เติมเครดิตในเว็บ OpenRouter\n"
            "2. สร้างคีย์ แล้วคัดลอก (ขึ้นต้นด้วย sk-or-)\n"
            "3. วางคีย์ด้านล่าง แล้วกดบันทึก"
        )
        root.addWidget(steps)
        links = QHBoxLayout()
        for text, page in (
            ("เปิดหน้าเติมเครดิต", CREDITS_PAGE), ("เปิดหน้าสร้างคีย์", KEYS_PAGE)
        ):
            button = QPushButton(text)
            button.setAutoDefault(False)
            button.clicked.connect(
                lambda _=False, page=page: QDesktopServices.openUrl(QUrl(page))
            )
            links.addWidget(button)
        links.addStretch(1)
        root.addLayout(links)

        row = QHBoxLayout()
        self.key_edit = QLineEdit(settings.get_key())
        self.key_edit.setPlaceholderText("วางคีย์ที่นี่")
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.show_button = QPushButton("แสดง")
        self.show_button.setCheckable(True)
        self.show_button.setAutoDefault(False)
        self.show_button.toggled.connect(self._show_key)
        row.addWidget(self.key_edit, 1)
        row.addWidget(self.show_button)
        root.addLayout(row)
        self.error = QLabel()
        self.error.setObjectName("status")
        self.error.setProperty("kind", "error")
        self.error.setTextFormat(Qt.TextFormat.PlainText)
        self.error.setWordWrap(True)
        self.error.hide()
        root.addWidget(self.error)

        actions = QHBoxLayout()
        self.delete_button = QPushButton("ลบคีย์")
        self.delete_button.setAutoDefault(False)
        self.delete_button.setVisible(bool(settings.get_key()))
        self.delete_button.clicked.connect(self.delete)
        close = QPushButton("ปิด")
        close.setAutoDefault(False)
        close.clicked.connect(self.reject)
        self.save_button = QPushButton("บันทึกคีย์")
        self.save_button.setObjectName("primary")
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self.save)
        actions.addWidget(self.delete_button)
        actions.addStretch(1)
        actions.addWidget(close)
        actions.addWidget(self.save_button)
        root.addLayout(actions)

    def _show_key(self, visible):
        self.key_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if visible
            else QLineEdit.EchoMode.Password
        )
        self.show_button.setText("ซ่อน" if visible else "แสดง")

    def save(self):
        key = self.key_edit.text().strip()
        # A key of another company must not be sent to OpenRouter.
        if not key.startswith("sk-or-") or not key.isascii() or " " in key:
            self.error.setText(
                "คีย์นี้ไม่ใช่ของ OpenRouter คีย์ต้องขึ้นต้นด้วย sk-or-"
            )
            self.error.show()
            return
        self.settings.set_key(key)
        self.accept()

    def delete(self):
        self.settings.set_key("")
        self.accept()
