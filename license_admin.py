"""Owner-only window for issuing customer licenses.

Never ship this to customers. It holds no key: signing uses
owner_tools/private_key.pem, which stays on the owner's computer.
"""
import sys
from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import QLocale, QMimeData, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import issue_license
import owner_key
from config.products import PRODUCTS
from license.license_manager import LicenseManager

LIFETIME = 0


def thai_date(value):
    return value.strftime("%d/%m/%Y")


class LicenseAdmin(QMainWindow):
    def __init__(self, root=issue_license.ROOT):
        super().__init__()
        self.root_dir = root
        self.rows = []
        self.last_path = None
        self.setWindowTitle("ออก License (เจ้าของเท่านั้น)")
        self.resize(960, 780)
        self._build()
        self.setStyleSheet(STYLE)
        self._days_changed()
        self.reload()
        self.check_key()

    def _build(self):
        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        title = QLabel("ออก License ลูกค้า")
        title.setObjectName("title")
        root.addWidget(title)

        # Shown only until the owner's signing folder has been added.
        self.tools_button = QPushButton(
            "ยังไม่พร้อมออกรหัส กดที่นี่เพื่อตั้งค่าคีย์"
        )
        self.tools_button.setObjectName("warn")
        self.tools_button.clicked.connect(self.setup_key)
        root.addWidget(self.tools_button)

        # One big button per program; the seller picks what was bought.
        product_row = QHBoxLayout()
        product_row.setSpacing(12)
        self.product_buttons = QButtonGroup(self)
        self.product_buttons.setExclusive(True)
        for index, product in enumerate(PRODUCTS):
            button = QPushButton(f"{product.label}\n{product.name}")
            button.setObjectName("product")
            button.setCheckable(True)
            self.product_buttons.addButton(button, index)
            product_row.addWidget(button)
        self.product_buttons.idClicked.connect(self._product_changed)
        root.addLayout(product_row)

        card = QFrame()
        card.setObjectName("card")
        grid = QGridLayout(card)
        grid.setContentsMargins(18, 16, 18, 16)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        root.addWidget(card)

        self.email = QLineEdit()
        self.email.setPlaceholderText("name@example.com")
        self.email.returnPressed.connect(self.create)
        grid.addWidget(QLabel("อีเมลลูกค้า"), 0, 0)
        grid.addWidget(self.email, 1, 0)

        days_row = QHBoxLayout()
        days_row.setSpacing(8)
        self.presets = QButtonGroup(self)
        self.presets.setExclusive(True)
        self.days = QSpinBox()
        self.days.setRange(LIFETIME, 9999)
        self.days.setValue(LIFETIME)
        self.days.setSpecialValueText("ไม่จำกัด")
        self.days.setSuffix(" วัน")
        self.days.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        for value in (LIFETIME, 30, 90, 365):
            button = QPushButton(f"{value} วัน" if value else "ขายขาด")
            button.setObjectName("preset")
            button.setCheckable(True)
            button.clicked.connect(
                lambda _=False, v=value: self.days.setValue(v)
            )
            self.presets.addButton(button, value)
            days_row.addWidget(button)
        days_row.addWidget(self.days)
        self.expire_label = QLabel()
        days_row.addWidget(self.expire_label, 1)
        self.days.valueChanged.connect(self._days_changed)
        grid.addWidget(QLabel("ระยะเวลาใช้งาน"), 2, 0)
        grid.addLayout(days_row, 3, 0)

        create_row = QHBoxLayout()
        self.create_button = QPushButton("ออกรหัส")
        self.create_button.setObjectName("primary")
        self.create_button.clicked.connect(self.create)
        self.program_button = QPushButton("คัดลอกไฟล์โปรแกรมส่งลูกค้า")
        self.program_button.setObjectName("ghost")
        self.program_button.clicked.connect(self.copy_program)
        create_row.addWidget(self.create_button, 2)
        create_row.addWidget(self.program_button, 1)
        root.addLayout(create_row)

        self.message = QLabel()
        self.message.setObjectName("message")
        self.message.setTextFormat(Qt.TextFormat.PlainText)
        self.message.setWordWrap(True)
        self.message.hide()
        root.addWidget(self.message)

        head = QHBoxLayout()
        self.count_label = QLabel()
        self.count_label.setObjectName("section")
        self.search = QLineEdit()
        self.search.setPlaceholderText("ค้นหาอีเมล")
        self.search.textChanged.connect(self.reload)
        head.addWidget(self.count_label, 1)
        head.addWidget(self.search, 1)
        root.addLayout(head)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["อีเมลลูกค้า", "โปรแกรม", "ใช้ได้ถึง", "สถานะ"]
        )
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.table.setShowGrid(False)
        self.table.verticalHeader().setDefaultSectionSize(38)
        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft)
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._selection_changed)
        root.addWidget(self.table, 1)

        actions = QHBoxLayout()
        self.renew_button = QPushButton("ออกรหัสใหม่ให้คนนี้")
        self.copy_button = QPushButton("คัดลอกข้อความส่งลูกค้า")
        self.folder_button = QPushButton("เปิดโฟลเดอร์")
        self.renew_button.clicked.connect(self.renew)
        self.copy_button.clicked.connect(self.copy_message)
        self.folder_button.clicked.connect(self.open_folder)
        for button in (
            self.renew_button, self.copy_button, self.folder_button
        ):
            button.setObjectName("ghost")
            button.setEnabled(False)
            actions.addWidget(button)
        root.addLayout(actions)

    def _days_changed(self, *_):
        days = self.days.value()
        self.expire_label.setText(
            "ใช้ได้ถึง " + thai_date(date.today() + timedelta(days=days - 1))
            if days else "ไม่มีวันหมดอายุ"
        )
        self.presets.setExclusive(False)
        for button in self.presets.buttons():
            button.setChecked(self.presets.id(button) == days)
        self.presets.setExclusive(True)

    def show_message(self, text, ok):
        self.message.setText(text)
        self.message.setProperty("ok", ok)
        self.message.style().unpolish(self.message)
        self.message.style().polish(self.message)
        self.message.show()

    def product(self):
        index = self.product_buttons.checkedId()
        return PRODUCTS[index] if index >= 0 else None

    def select_product(self, product):
        index = PRODUCTS.index(product)
        self.product_buttons.button(index).setChecked(True)
        self._product_changed()

    def _product_changed(self, *_):
        self.create_button.setText(f"ออกรหัส {self.product().name}")

    def check_key(self):
        try:
            ready = owner_key.status(self.root_dir) == "ready"
        except RuntimeError as ex:
            self.show_message(str(ex), False)
            ready = False
        self.tools_button.setVisible(not ready)
        self.create_button.setEnabled(ready)
        return ready

    def setup_key(self):
        """Choose the owner's existing key, or make the first one."""
        try:
            if owner_key.status(self.root_dir) == "mismatch":
                owner_key.use(self.root_dir)
                rebuild = True
            else:
                box = QMessageBox(self)
                box.setWindowTitle("ตั้งค่าคีย์ออก License")
                box.setText("เคยมีไฟล์ private_key.pem อยู่แล้วหรือไม่?")
                box.setInformativeText(
                    "ถ้ามี ให้เลือกไฟล์เดิม รหัสที่เคยออกจะยังใช้ได้\n"
                    "ถ้าไม่มีหรือหาไม่เจอ ให้สร้างใหม่ "
                    "รหัสเก่าจะใช้กับโปรแกรมรุ่นนี้ไม่ได้"
                )
                choose = box.addButton(
                    "เลือกไฟล์เดิม", QMessageBox.ButtonRole.AcceptRole
                )
                create = box.addButton(
                    "สร้างคีย์ใหม่", QMessageBox.ButtonRole.ActionRole
                )
                box.addButton("ยกเลิก", QMessageBox.ButtonRole.RejectRole)
                box.exec()
                if box.clickedButton() is choose:
                    path, _ = QFileDialog.getOpenFileName(
                        self, "เลือก private_key.pem", "", "Key (*.pem)"
                    )
                    if not path:
                        return
                    rebuild = owner_key.import_key(self.root_dir, path)
                elif box.clickedButton() is create:
                    rebuild = owner_key.create(self.root_dir)
                else:
                    return
        except (OSError, RuntimeError) as ex:
            self.show_message(f"ตั้งค่าคีย์ไม่สำเร็จ: {ex}", False)
            return
        if self.check_key():
            self.show_message(
                "ตั้งค่าคีย์แล้ว สำรองโฟลเดอร์ owner_tools ไว้ด้วย" + (
                    "\nปิดหน้าต่างนี้แล้วสร้างไฟล์โปรแกรมใหม่ด้วย SETUP.bat "
                    "ก่อนส่งให้ลูกค้า" if rebuild else ""
                ), True
            )

    def copy_program(self):
        product = self.product()
        if product is None:
            self.show_message("เลือกโปรแกรมที่ลูกค้าซื้อก่อน", False)
            return
        path = Path(self.root_dir) / "release" / product.zip_name
        if not path.is_file():
            self.show_message(
                f"ยังไม่มีไฟล์ {product.zip_name} ให้รัน SETUP.bat ก่อน",
                False,
            )
            return
        data = QMimeData()
        data.setUrls([QUrl.fromLocalFile(str(path))])
        QApplication.clipboard().setMimeData(data)
        self.show_message(
            f"คัดลอก {path.name} แล้ว ไปวางในแชทหรืออัปโหลดขึ้น "
            "Google Drive ได้เลย", True
        )

    def create(self):
        if not self.check_key():
            return
        product = self.product()
        if product is None:
            self.show_message("เลือกโปรแกรมที่ลูกค้าซื้อก่อน", False)
            return
        email = self.email.text().strip().lower()
        try:
            path, _ = issue_license.issue(
                product, email, self.days.value() or None, self.root_dir
            )
        except Exception as ex:
            self.show_message(f"ออกรหัสไม่สำเร็จ: {ex}", False)
            return

        self.email.clear()
        self.search.clear()
        self.reload(select=path)
        self.copy_message()
        self.show_message(
            f"ออกรหัส {product.name} ให้ {email} และคัดลอกข้อความแล้ว วางในแชทลูกค้าได้เลย",
            True,
        )

    def reload(self, *_, select=None):
        needle = self.search.text().strip().casefold()
        every = issue_license.list_issued(self.root_dir)
        self.rows = [
            row for row in every
            if needle in row["customer"].casefold()
        ]
        today = date.today()
        active = sum(row["expire"] >= today for row in every)
        self.count_label.setText(
            f"ออกรหัสแล้ว {len(every)} รายการ  •  ใช้งานได้ {active}"
        )
        self.table.clearSelection()
        self.table.setRowCount(len(self.rows))
        for index, row in enumerate(self.rows):
            left = (row["expire"] - today).days
            lifetime = row["expire"] >= LicenseManager.LIFETIME
            if lifetime:
                status, color = "ขายขาด", "#15803d"
            elif left < 0:
                status, color = "หมดอายุ", "#b91c1c"
            elif left <= 7:
                status, color = f"เหลือ {left} วัน", "#b45309"
            else:
                status, color = f"เหลือ {left} วัน", "#15803d"
            values = (
                row["customer"], row["product"].name,
                "ไม่จำกัด" if lifetime else thai_date(row["expire"]),
                status,
            )
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 3:
                    item.setForeground(QColor(color))
                self.table.setItem(index, column, item)
            if select is not None and row["path"] == select:
                self.table.selectRow(index)
        self._selection_changed()

    def selected(self):
        rows = self.table.selectionModel().selectedRows()
        return self.rows[rows[0].row()] if rows else None

    def _selection_changed(self):
        enabled = self.selected() is not None
        for button in (
            self.renew_button, self.copy_button, self.folder_button
        ):
            button.setEnabled(enabled)

    def renew(self):
        row = self.selected()
        if row:
            self.select_product(row["product"])
            self.email.setText(row["customer"])
            self.show_message(
                "ใส่ข้อมูลให้แล้ว เลือกระยะเวลา แล้วกดออกรหัส "
                "(เริ่มนับจากวันนี้ ไม่บวกวันที่เหลือเดิม)",
                True,
            )

    def copy_message(self):
        row = self.selected()
        if row:
            # The code goes last: the program reads everything after TA1-.
            QApplication.clipboard().setText(
                f"ขอบคุณที่ซื้อ {row['product'].name}\n"
                f"เปิด {row['product'].exe}.exe แล้วใส่อีเมลและรหัสนี้ครั้งเดียว\n"
                f"\nอีเมล: {row['customer']}\nรหัส:\n{row['code']}"
            )
            self.show_message(
                f"คัดลอกข้อความของ {row['customer']} แล้ว", True
            )

    def open_folder(self):
        row = self.selected()
        if row:
            QDesktopServices.openUrl(
                QUrl.fromLocalFile(str(row["path"].parent))
            )


STYLE = """
QWidget#central { background: #eef3fb; }
QWidget {
    color: #0b1f4b; font-size: 14px;
    font-family: "Segoe UI", "Leelawadee UI", "Tahoma";
}
QLabel { background: transparent; }
QLabel#title { font-size: 24px; font-weight: 800; }
QLabel#section { font-weight: 700; }
QLabel#message {
    background: #fee2e2; color: #991b1b;
    border-radius: 8px; padding: 10px 12px;
}
QLabel#message[ok="true"] { background: #dcfce7; color: #14532d; }
QFrame#card { background: white; border-radius: 12px; }
QLineEdit, QSpinBox {
    background: white; border: 1px solid #b9c6de; border-radius: 8px;
    min-height: 36px; padding: 0 10px;
}
QLineEdit:focus, QSpinBox:focus { border: 2px solid #1557e6; }
QPushButton {
    border-radius: 8px; min-height: 36px; padding: 0 14px; font-weight: 700;
}
QPushButton#primary {
    background: #1557e6; color: white; min-height: 46px; border: none;
}
QPushButton#primary:hover { background: #0f46c0; }
QPushButton#primary:disabled { background: #8aa5dd; }
QPushButton#warn {
    background: #ffd84a; border: none; min-height: 44px;
}
QPushButton#product {
    background: white; border: 2px solid #b9c6de; min-height: 64px;
    font-size: 16px;
}
QPushButton#product:hover { border-color: #1557e6; }
QPushButton#product:checked {
    background: #0b1f4b; color: white; border-color: #0b1f4b;
}
QPushButton#ghost, QPushButton#preset {
    background: white; border: 1px solid #b9c6de;
}
QPushButton#ghost:hover, QPushButton#preset:hover { border-color: #1557e6; }
QPushButton#ghost:disabled { color: #94a3b8; background: #f1f5f9; }
QPushButton#preset:checked {
    background: #16a34a; color: white; border-color: #16a34a;
}
QTableWidget {
    background: white; border: none; border-radius: 8px;
    selection-background-color: #dbe7ff; selection-color: #0b1f4b;
}
QTableWidget::item { padding: 0 10px; }
QHeaderView::section {
    background: #dde6f5; border: none; padding: 9px 10px; font-weight: 700;
}
"""


def setup_only():
    """Used by SETUP.bat before building: 0 when the key is ready."""
    window = LicenseAdmin()
    if owner_key.status(window.root_dir) != "ready":
        window.setup_key()
    return 0 if window.check_key() else 1


def main():
    QLocale.setDefault(
        QLocale(QLocale.Language.English, QLocale.Country.UnitedStates)
    )
    app = QApplication(sys.argv)
    if "--key" in sys.argv:
        return setup_only()
    window = LicenseAdmin()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
