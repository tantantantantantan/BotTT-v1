"""Owner-only window for issuing customer licenses.

Never ship this to customers. It holds no key: signing is done by
owner_tools/generate_license.py, which stays on the owner's computer.
"""
import sys
from datetime import date, timedelta

from PySide6.QtCore import QLocale, QMimeData, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

import issue_license
from config.app_info import APP_NAME

ERRORS_TH = {
    "Customer name is empty": "กรุณาใส่ชื่อลูกค้า",
    "Machine ID must look like 8A21-F392-17BC-CC11":
        "Machine ID ไม่ถูกต้อง ต้องเป็นรูปแบบ 8A21-F392-17BC-CC11",
}


def thai_date(value):
    return value.strftime("%d/%m/%Y")


class LicenseAdmin(QMainWindow):
    def __init__(self, root=issue_license.ROOT):
        super().__init__()
        self.root_dir = root
        self.rows = []
        self.last_path = None
        self.setWindowTitle(f"{APP_NAME} - ออก License (เจ้าของเท่านั้น)")
        self.resize(940, 720)
        self._build()
        self.setStyleSheet(STYLE)
        self._days_changed()
        self.reload()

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

        card = QFrame()
        card.setObjectName("card")
        grid = QGridLayout(card)
        grid.setContentsMargins(18, 16, 18, 16)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(8)
        root.addWidget(card)

        self.customer = QLineEdit()
        self.customer.setPlaceholderText("ชื่อลูกค้า หรือชื่อ Facebook")
        self.machine = QLineEdit()
        self.machine.setPlaceholderText("8A21-F392-17BC-CC11")
        paste = QPushButton("วาง")
        paste.setObjectName("ghost")
        paste.clicked.connect(
            lambda: self.machine.setText(
                QApplication.clipboard().text().strip().upper()
            )
        )
        grid.addWidget(QLabel("ชื่อลูกค้า"), 0, 0)
        grid.addWidget(QLabel("Machine ID"), 0, 1)
        grid.addWidget(self.customer, 1, 0)
        grid.addWidget(self.machine, 1, 1)
        grid.addWidget(paste, 1, 2)

        days_row = QHBoxLayout()
        days_row.setSpacing(8)
        self.presets = QButtonGroup(self)
        self.presets.setExclusive(True)
        self.days = QSpinBox()
        self.days.setRange(1, 9999)
        self.days.setValue(30)
        self.days.setSuffix(" วัน")
        self.days.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        for value in (7, 30, 90, 365):
            button = QPushButton(f"{value} วัน")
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
        grid.addLayout(days_row, 3, 0, 1, 3)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)

        self.create_button = QPushButton("ออก License")
        self.create_button.setObjectName("primary")
        self.create_button.clicked.connect(self.create)
        root.addWidget(self.create_button)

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
        self.search.setPlaceholderText("ค้นหาชื่อหรือ Machine ID")
        self.search.textChanged.connect(self.reload)
        head.addWidget(self.count_label, 1)
        head.addWidget(self.search, 1)
        root.addLayout(head)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(
            ["ลูกค้า", "Machine ID", "ใช้ได้ถึง", "สถานะ"]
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
        self.renew_button = QPushButton("ต่ออายุลูกค้าคนนี้")
        self.copy_button = QPushButton("คัดลอกไฟล์ License")
        self.folder_button = QPushButton("เปิดโฟลเดอร์")
        self.renew_button.clicked.connect(self.renew)
        self.copy_button.clicked.connect(self.copy_file)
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

    def create(self):
        name = self.customer.text().strip()
        self.create_button.setEnabled(False)
        try:
            path, expire = issue_license.issue(
                name, self.machine.text(), self.days.value(), self.root_dir
            )
        except Exception as ex:
            self.show_message(
                "ออก License ไม่สำเร็จ: " + ERRORS_TH.get(str(ex), str(ex)),
                False,
            )
            return
        finally:
            self.create_button.setEnabled(True)

        self.customer.clear()
        self.machine.clear()
        self.search.clear()
        self.reload(select=path)
        self.show_message(
            f"ออก License ให้ {name} แล้ว ใช้ได้ถึง "
            f"{thai_date(date.fromisoformat(expire))}  "
            "กด \"คัดลอกไฟล์ License\" แล้วไปวางในแชทลูกค้า",
            True,
        )

    def reload(self, *_, select=None):
        needle = self.search.text().strip().casefold()
        every = issue_license.list_issued(self.root_dir)
        self.rows = [
            row for row in every
            if needle in row["customer"].casefold()
            or needle in row["machine"].casefold()
        ]
        today = date.today()
        active = sum(row["expire"] >= today for row in every)
        self.count_label.setText(
            f"License ที่ออกแล้ว {len(every)} รายการ  •  ใช้งานได้ {active}"
        )
        self.table.clearSelection()
        self.table.setRowCount(len(self.rows))
        for index, row in enumerate(self.rows):
            left = (row["expire"] - today).days
            if left < 0:
                status, color = "หมดอายุ", "#b91c1c"
            elif left <= 7:
                status, color = f"เหลือ {left} วัน", "#b45309"
            else:
                status, color = f"เหลือ {left} วัน", "#15803d"
            values = (
                row["customer"], row["machine"],
                thai_date(row["expire"]), status,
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
            self.customer.setText(row["customer"])
            self.machine.setText(row["machine"])
            self.show_message(
                "ใส่ข้อมูลลูกค้าให้แล้ว เลือกจำนวนวัน แล้วกดออก License "
                "(เริ่มนับจากวันนี้ ไม่บวกวันที่เหลือเดิม)",
                True,
            )

    def copy_file(self):
        row = self.selected()
        if row:
            data = QMimeData()
            data.setUrls([QUrl.fromLocalFile(str(row["path"]))])
            QApplication.clipboard().setMimeData(data)
            self.show_message(
                f"คัดลอก license.json ของ {row['customer']} แล้ว", True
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
    background: #1557e6; color: white; min-height: 44px; border: none;
}
QPushButton#primary:hover { background: #0f46c0; }
QPushButton#primary:disabled { background: #8aa5dd; }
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


def main():
    QLocale.setDefault(
        QLocale(QLocale.Language.English, QLocale.Country.UnitedStates)
    )
    app = QApplication(sys.argv)
    window = LicenseAdmin()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
