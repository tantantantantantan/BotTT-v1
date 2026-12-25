import threading
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import (
    QMimeData,
    QObject,
    QPoint,
    QStandardPaths,
    Qt,
    QTimer,
    QUrl,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QDesktopServices,
    QImage,
    QImageReader,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from clip import product_link, prompts, providers
from clip.secret_store import Settings
from config.products import CLIP

RATIO_LABELS = {
    "9:16": "9:16\nTikTok, Reels",
    "1:1": "1:1\nโพสต์",
    "16:9": "16:9\nYouTube",
    "3:4": "3:4\nแนวตั้ง",
    "4:3": "4:3\nแนวนอน",
}
KEY_PAGES = {
    "free": "https://bigmodel.cn/usercenter/proj-mgmt/apikeys",
    "paid": "https://openrouter.ai/settings/keys",
    "google": "https://aistudio.google.com/apikey",
}
KEY_HINTS = {
    "free": "วาง API Key ตัวฟรี",
    "paid": "วาง OpenRouter API Key",
    "google": "วาง Google AI Studio API Key",
}


class ComboBox(QComboBox):
    """Draws its own arrow: a styled one is ugly or missing on Windows."""

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#42526f"), 2))
        x, y = self.width() - 17, self.height() // 2
        painter.drawPolyline(
            [QPoint(x - 4, y - 2), QPoint(x, y + 2), QPoint(x + 4, y - 2)]
        )
        painter.end()


class Signals(QObject):
    progress = Signal(str)
    done = Signal(str)
    failed = Signal(str, bool)  # message, job can still be collected
    stopped = Signal()
    prices = Signal()
    product = Signal(str, str, bytes)  # link, name, picture


class ClipWindow(QMainWindow):
    def __init__(self, license_result=None, settings=None, output=None):
        super().__init__()
        self.settings = settings or Settings()
        self.output = Path(output) if output else self._default_output()
        self.license_result = license_result
        self.worker = None
        self.stop_flag = threading.Event()
        self.image_path = ""
        self.last_clip = None
        self.auto_prompt = ""
        self.key_slot = ""
        self.link = ""

        self.signals = Signals()
        self.signals.progress.connect(self._show_info)
        self.signals.done.connect(self._on_done)
        self.signals.failed.connect(self._on_failed)
        self.signals.stopped.connect(self._on_stopped)
        self.signals.prices.connect(self._update_cost)
        self.signals.product.connect(self._on_product)
        self.link_timer = QTimer(self, singleShot=True, interval=400)
        self.link_timer.timeout.connect(self._read_link)
        self.setAcceptDrops(True)

        self.setWindowTitle(f"{CLIP.name} v{CLIP.version}")
        self.resize(980, 800)
        self.setMinimumSize(860, 700)
        self._build()
        self.setStyleSheet(STYLE)
        self._apply_template()
        self._set_mode(self.settings.get("mode", "free"))
        self._refresh_pending()

    @staticmethod
    def _default_output():
        movies = QStandardPaths.writableLocation(
            QStandardPaths.StandardLocation.MoviesLocation
        )
        return Path(movies or Path.home()) / CLIP.name

    # ------------------------------------------------------------ layout

    def _build(self):
        central = QWidget()
        central.setObjectName("central")
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(12)

        head = QHBoxLayout()
        title = QLabel(CLIP.name)
        title.setObjectName("title")
        head.addWidget(title, 1)
        if self.license_result is not None:
            owner = QLabel(self.license_result.customer)
            owner.setTextFormat(Qt.TextFormat.PlainText)
            owner.setObjectName("hint")
            head.addWidget(owner)
        root.addLayout(head)

        # Free / paid switch and the key for that service
        card = self._card(root)
        self.free_button = QPushButton("ใช้ฟรี")
        self.paid_button = QPushButton("แบบเสียเงิน")
        self.mode_group = QButtonGroup(self)
        switch = QHBoxLayout()
        switch.setSpacing(0)
        for button, name in (
            (self.free_button, "left"), (self.paid_button, "right")
        ):
            button.setObjectName(name)
            button.setCheckable(True)
            self.mode_group.addButton(button)
            switch.addWidget(button)
        self.free_button.clicked.connect(lambda: self._switch("free"))
        self.paid_button.clicked.connect(lambda: self._switch("paid"))
        self.model_box = ComboBox()
        for model in providers.PAID_MODELS:
            self.model_box.addItem(model.label, model.id)
        saved = self.model_box.findData(self.settings.get("model"))
        self.model_box.setCurrentIndex(max(saved, 0))
        self.model_box.currentIndexChanged.connect(self._model_changed)
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.editingFinished.connect(self._save_key)
        self.show_key = QPushButton("แสดง")
        self.show_key.setCheckable(True)
        self.show_key.toggled.connect(self._toggle_key)
        self.get_key = QPushButton("เปิดหน้ารับคีย์")
        self.get_key.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(KEY_PAGES[self.service()]))
        )
        self.mode_hint = QLabel()
        self.mode_hint.setObjectName("hint")
        self.mode_hint.setWordWrap(True)
        card.addLayout(switch, 0, 0)
        card.addWidget(self.key_edit, 0, 1)
        card.addWidget(self.show_key, 0, 2)
        card.addWidget(self.get_key, 0, 3)
        card.addWidget(self.model_box, 1, 0)
        card.addWidget(self.mode_hint, 1, 1, 1, 3)
        card.setColumnStretch(1, 1)

        # What the clip is about
        card = self._card(root)
        self.template_box = ComboBox()
        self.template_box.addItems([label for label, _ in prompts.TEMPLATES])
        self.template_box.currentIndexChanged.connect(self._apply_template)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("พิมพ์ชื่อ หรือวางลิงก์สินค้า")
        self.detail_edit = QLineEdit()
        self.detail_edit.setPlaceholderText(
            "เช่น orange liquid, fresh orange slices around it"
        )
        self.name_edit.textChanged.connect(self._name_changed)
        self.detail_edit.textChanged.connect(self._sync_prompt)
        for column, (label, widget) in enumerate((
            ("แบบคลิป", self.template_box),
            ("ชื่อสินค้า หรือลิงก์สินค้า", self.name_edit),
            ("จุดเด่นหรือรายละเอียด", self.detail_edit),
        )):
            card.addWidget(QLabel(label), 0, column)
            card.addWidget(widget, 1, column)
            card.setColumnStretch(column, (2, 3, 4)[column])
        prompt_head = QHBoxLayout()
        prompt_head.addWidget(QLabel("คำสั่งสร้างคลิป (แก้ได้ทุกคำ)"), 1)
        self.reset_button = QPushButton("กลับไปใช้คำสั่งตั้งต้น")
        self.reset_button.setObjectName("link")
        self.reset_button.clicked.connect(self._apply_template)
        prompt_head.addWidget(self.reset_button)
        card.addLayout(prompt_head, 2, 0, 1, 3)
        self.prompt_edit = QPlainTextEdit()
        self.prompt_edit.setMinimumHeight(96)
        self.prompt_edit.setTabChangesFocus(True)
        card.addWidget(self.prompt_edit, 3, 0, 1, 3)

        # Shape, length, sound, picture
        card = self._card(root)
        ratios = QHBoxLayout()
        ratios.setSpacing(8)
        self.ratio_group = QButtonGroup(self)
        for index, ratio in enumerate(providers.RATIOS):
            button = QPushButton(RATIO_LABELS[ratio])
            button.setObjectName("ratio")
            button.setCheckable(True)
            button.setChecked(ratio == self.settings.get("ratio", "9:16"))
            self.ratio_group.addButton(button, index)
            ratios.addWidget(button)
        if self.ratio_group.checkedId() < 0:
            self.ratio_group.button(0).setChecked(True)
        self.seconds_box = ComboBox()
        self.seconds_box.addItem("10 วินาที", 10)
        self.seconds_box.addItem("5 วินาที", 5)
        self.seconds_box.currentIndexChanged.connect(self._update_cost)
        self.sound_box = QCheckBox("ใส่เสียงประกอบ")
        self.sound_box.setChecked(True)
        self.image_button = QPushButton("เลือกรูปสินค้า (ไม่บังคับ)")
        self.image_button.clicked.connect(self._choose_image)
        self.paste_button = QPushButton("วางรูปที่คัดลอก")
        self.paste_button.clicked.connect(self.paste_image)
        self.image_clear = QPushButton("เอารูปออก")
        self.image_clear.clicked.connect(lambda: self.set_image(""))
        self.image_view = QLabel()
        self.image_view.setFixedSize(64, 64)
        self.image_view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        card.addWidget(QLabel("ขนาดจอ"), 0, 0)
        card.addWidget(QLabel("ความยาว"), 0, 1)
        card.addLayout(ratios, 1, 0)
        card.addWidget(self.seconds_box, 1, 1)
        card.addWidget(self.sound_box, 1, 2)
        pictures = QHBoxLayout()
        pictures.setSpacing(8)
        pictures.addWidget(self.image_button)
        pictures.addWidget(self.paste_button)
        pictures.addWidget(self.image_view)
        pictures.addWidget(self.image_clear)
        pictures.addStretch(1)
        card.addLayout(pictures, 2, 0, 1, 3)
        card.setColumnStretch(0, 1)
        self.set_image("")

        actions = QHBoxLayout()
        self.create_button = QPushButton("สร้างคลิป")
        self.create_button.setObjectName("primary")
        self.create_button.clicked.connect(self.create)
        self.pending_button = QPushButton("รับคลิปที่ค้างอยู่")
        self.pending_button.clicked.connect(self.collect_pending)
        self.discard_button = QPushButton("ทิ้งคลิปที่ค้าง")
        self.discard_button.clicked.connect(self.discard_pending)
        self.stop_button = QPushButton("หยุดรอ")
        self.stop_button.clicked.connect(self.stop)
        actions.addWidget(self.create_button, 1)
        actions.addWidget(self.pending_button)
        actions.addWidget(self.discard_button)
        actions.addWidget(self.stop_button)
        root.addLayout(actions)

        self.status = QLabel()
        self.status.setObjectName("status")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(52)
        root.addWidget(self.status)
        results = QHBoxLayout()
        self.play_button = QPushButton("เปิดดูคลิป")
        self.play_button.clicked.connect(lambda: self._open(self.last_clip))
        self.folder_button = QPushButton("เปิดโฟลเดอร์คลิป")
        self.folder_button.clicked.connect(self._open_folder)
        results.addWidget(self.play_button)
        results.addWidget(self.folder_button)
        results.addStretch(1)
        root.addLayout(results)
        self.play_button.setEnabled(False)
        self._show_info("พร้อมสร้างคลิป")

    @staticmethod
    def _card(root):
        card = QFrame()
        card.setObjectName("card")
        grid = QGridLayout(card)
        grid.setContentsMargins(16, 12, 16, 12)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        root.addWidget(card)
        return grid

    # ------------------------------------------------------------ form

    def _switch(self, mode):
        self._set_mode(mode)
        # An old message about the other service would only confuse.
        if not self._busy() and not self.settings.get("pending"):
            self._show_info("พร้อมสร้างคลิป")

    def _set_mode(self, mode):
        self.mode = "paid" if mode == "paid" else "free"
        paid = self.mode == "paid"
        self.settings.set("mode", self.mode)
        (self.paid_button if paid else self.free_button).setChecked(True)
        self.model_box.setVisible(paid)
        if paid and not getattr(self, "price_thread", None):
            self.price_thread = threading.Thread(
                target=self._load_prices, daemon=True
            )
            self.price_thread.start()
        self._model_changed()

    def _load_prices(self):
        if providers.refresh_prices():
            self.signals.prices.emit()

    def _save_key(self):
        # key_slot is the service whose key the field shows right now.
        if self.key_slot:
            text = self.key_edit.text().strip()
            if text != self.settings.get_key(self.key_slot):
                self.settings.set_key(self.key_slot, text)

    def _load_key(self):
        self._save_key()
        self.key_slot = self.service()
        self.key_edit.setText(self.settings.get_key(self.key_slot))
        self.key_edit.setPlaceholderText(KEY_HINTS[self.key_slot])

    def _move_wrong_key(self):
        """A key pasted under another service: move it, send it nowhere."""
        key = self.key_edit.text().strip()
        owner = providers.key_service(key)
        if owner in ("", self.service()):
            return False
        self.key_edit.clear()
        self._save_key()
        self.settings.set_key(owner, key)
        index = [m.service for m in providers.PAID_MODELS].index(owner)
        self.model_box.setCurrentIndex(index)
        self._set_mode("paid")
        name = providers.SERVICES[owner].name
        self._show_error(
            f"คีย์นี้เป็นของ {name} จึงย้ายไปที่แบบเสียเงินให้แล้ว "
            "ยังไม่ได้สร้างคลิป\nดูราคาบนปุ่ม แล้วกดสร้างอีกครั้งถ้าต้องการ"
        )
        return True

    def service(self):
        return self.model().service if self.mode == "paid" else "free"

    def _toggle_key(self, visible):
        self.key_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if visible
            else QLineEdit.EchoMode.Password
        )
        self.show_key.setText("ซ่อน" if visible else "แสดง")

    def model(self):
        return providers.PAID_MODELS[self.model_box.currentIndex()]

    def _model_changed(self, *_):
        paid = self.mode == "paid"
        self.settings.set("model", self.model().id)
        self._load_key()
        allowed = self.model().ratios if paid else providers.RATIOS
        for index, ratio in enumerate(providers.RATIOS):
            self.ratio_group.button(index).setEnabled(ratio in allowed)
        if self.ratio() not in allowed:
            self.ratio_group.button(
                providers.RATIOS.index(allowed[0])
            ).setChecked(True)
        self.sound_box.setEnabled(not paid or self.model().sound)
        self._update_cost()

    def _update_cost(self, *_):
        if self.mode == "paid":
            name = providers.SERVICES[self.service()].name
            cost = self.model().cost(self.seconds_box.currentData())
            self.mode_hint.setText(
                f"คลิปนี้ประมาณ ${cost:.2f} ตัดจากเครดิต {name} ของคุณ "
                f"ราคาจริงดูได้ในเว็บ {name}"
            )
            self.create_button.setText(f"สร้างคลิป (ประมาณ ${cost:.2f})")
        else:
            self.mode_hint.setText(
                "CogVideoX-Flash สร้างฟรี อาจต้องรอคิว มีลายน้ำ AI "
                "และอาจได้คลิปสั้นกว่า 10 วินาที"
            )
            self.create_button.setText("สร้างคลิปฟรี")

    def _template_text(self):
        name = self.name_edit.text()
        return prompts.build(
            self.template_box.currentIndex(),
            "" if product_link.find_link(name) else name,
            self.detail_edit.text(), bool(self.image_path),
        )

    def _apply_template(self, *_):
        self.auto_prompt = self._template_text()
        self.prompt_edit.setPlainText(self.auto_prompt)

    def _sync_prompt(self, *_):
        # Keep the customer's own edits: only refresh untouched text.
        if self.prompt_edit.toPlainText() == self.auto_prompt:
            self._apply_template()

    # ------------------------------------------------------------ product link

    def _name_changed(self, *_):
        self._sync_prompt()
        self.link_timer.start()

    def _read_link(self):
        link = product_link.find_link(self.name_edit.text())
        if not link or link == self.link:
            return
        self.link = link
        self._show_info("กำลังดึงชื่อและรูปสินค้าจากลิงก์")

        def work():
            name, picture = product_link.fetch(link)
            self.signals.product.emit(link, name, picture)

        threading.Thread(target=work, daemon=True).start()

    def _on_product(self, link, name, picture):
        if link != self.link:
            return
        self.link = ""
        if link not in self.name_edit.text():
            return  # the customer typed something else meanwhile
        self.name_edit.setText(name)
        got_picture = bool(picture) and self._use_image(
            QImage.fromData(picture)
        )
        missing = [] if name else ["พิมพ์ชื่อสินค้า"]
        if not got_picture:
            missing.append(
                "คลิกขวาที่รูปในหน้าสินค้า เลือกคัดลอกรูปภาพ "
                "แล้วกด “วางรูปที่คัดลอก”"
            )
        if missing:
            self._show_info(
                "ร้านนี้ไม่ให้ดึงข้อมูลครบ กรุณาทำเอง: " + " และ ".join(missing)
            )
        else:
            self._show_info(
                "ได้ชื่อและรูปสินค้าแล้ว ตรวจให้ถูกต้องก่อนกดสร้าง", ok=True
            )

    def ratio(self):
        return providers.RATIOS[self.ratio_group.checkedId()]

    def _choose_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "เลือกรูปสินค้า", "", "รูปภาพ (*.jpg *.jpeg *.png)"
        )
        if path:
            self.set_image(path)

    def set_image(self, path):
        if not path:
            self._show_image("")
            return
        reader = QImageReader(path)
        reader.setAutoTransform(True)  # phone photos carry their rotation
        reader.setDecideFormatFromContent(True)
        if not self._use_image(reader.read()):
            self._show_error("เปิดรูปนี้ไม่ได้ กรุณาใช้ไฟล์ JPG หรือ PNG")

    def paste_image(self):
        data = QApplication.clipboard().mimeData() or QMimeData()
        if data.hasImage() and self._use_image(QImage(data.imageData())):
            return
        files = [url.toLocalFile() for url in data.urls() if url.isLocalFile()]
        if files:
            self.set_image(files[0])
            return
        self._show_error(
            "ยังไม่มีรูปที่คัดลอกไว้ คลิกขวาที่รูปสินค้าในเว็บ "
            "เลือกคัดลอกรูปภาพ แล้วกดปุ่มนี้อีกครั้ง"
        )

    def dragEnterEvent(self, event):
        if any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            if url.isLocalFile():
                self.set_image(url.toLocalFile())
                event.acceptProposedAction()
                return

    def _use_image(self, image):
        """Keep a copy every service accepts: JPG, white behind, not huge."""
        if image.isNull():
            return False
        if max(image.width(), image.height()) > 1920:
            image = image.scaled(
                1920, 1920, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        flat = QImage(image.size(), QImage.Format.Format_RGB32)
        flat.fill(Qt.GlobalColor.white)
        painter = QPainter(flat)
        painter.drawImage(0, 0, image)
        painter.end()
        path = self.settings.path.parent / "product.jpg"
        path.parent.mkdir(parents=True, exist_ok=True)
        if not flat.save(str(path), "JPG", 92):
            return False
        self._show_image(str(path))
        return True

    def _show_image(self, path):
        self.image_path = path
        # Read through memory: Qt would otherwise show a cached older picture.
        pixmap = QPixmap()
        if path:
            pixmap.loadFromData(Path(path).read_bytes())
            pixmap = pixmap.scaled(
                64, 64, Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        self.image_view.setPixmap(pixmap)
        self.image_view.setVisible(bool(path))
        self.image_clear.setVisible(bool(path))
        self._sync_prompt()

    # ------------------------------------------------------------ work

    def _provider(self, service):
        self._save_key()
        provider = providers.SERVICES[service](self.settings.get_key(service))
        if self.mode == "paid" and service == self.model().service:
            provider.model = self.model()
        return provider

    def create(self):
        if self._busy():
            return
        if self._move_wrong_key():
            return
        self._save_key()
        if product_link.find_link(self.name_edit.text()):
            self._read_link()
            self._show_info("รอดึงข้อมูลจากลิงก์สักครู่ แล้วกดสร้างอีกครั้ง")
            return
        prompt = self.prompt_edit.toPlainText().strip()
        if not prompt:
            self._show_error("กรุณาเขียนคำสั่งสร้างคลิปก่อน")
            return
        try:
            provider = self._provider(self.service())
        except providers.ClipError as ex:
            self._show_error(str(ex))
            return
        request = providers.ClipRequest(
            prompt=prompt, ratio=self.ratio(),
            seconds=self.seconds_box.currentData(),
            sound=self.sound_box.isChecked(), image=self.image_path,
        )
        self.settings.set("ratio", request.ratio)
        self._start(provider, self.service(), request=request)

    def collect_pending(self):
        pending = self.settings.get("pending")
        if self._busy() or not pending:
            return
        try:
            provider = self._provider(pending["mode"])
        except providers.ClipError as ex:
            self._show_error(str(ex))
            return
        self._start(provider, pending["mode"], job=pending["job"])

    def discard_pending(self):
        if not self._busy():
            self.settings.set("pending", None)
            self._refresh_pending()
            self._show_info("ทิ้งงานที่ค้างแล้ว พร้อมสร้างคลิปใหม่")

    def _busy(self):
        return self.worker is not None and self.worker.is_alive()

    def _start(self, provider, mode, request=None, job=None):
        self.stop_flag.clear()
        self._running(True)
        self._show_info("กำลังส่งคำสั่ง")
        self.worker = threading.Thread(
            target=self._run, args=(provider, mode, request, job), daemon=True
        )
        self.worker.start()

    def _run(self, provider, mode, request, job):
        try:
            if job is None:
                job = provider.submit(request)
                # Saved at once, so a clip that was paid for is never lost.
                self.settings.set("pending", {"mode": mode, "job": job})
            name = datetime.now().strftime("clip_%Y%m%d_%H%M%S.mp4")
            path = providers.finish(
                provider, job, self.output / name,
                self.signals.progress.emit, self.stop_flag.is_set,
            )
            self.settings.set("pending", None)
            self.signals.done.emit(str(path))
        except providers.Stopped:
            self.signals.stopped.emit()
        except TimeoutError as ex:
            self.signals.failed.emit(str(ex), True)
        except providers.ClipError as ex:
            # A bad key can be fixed; every other answer ends the job.
            keep = job is not None and getattr(ex, "code", 0) in (401, 403)
            if not keep and job is not None:
                self.settings.set("pending", None)
            self.signals.failed.emit(str(ex), keep)
        except Exception as ex:
            self.signals.failed.emit(
                f"บันทึกคลิปไม่สำเร็จ: {ex}", job is not None
            )

    def stop(self):
        self.stop_flag.set()

    def _running(self, running):
        self.create_button.setEnabled(not running)
        self.stop_button.setVisible(running)
        if running:
            self.pending_button.hide()
            self.discard_button.hide()
        else:
            self._refresh_pending()

    def _refresh_pending(self):
        self.stop_button.hide()
        pending = bool(self.settings.get("pending"))
        self.pending_button.setVisible(pending)
        self.discard_button.setVisible(pending)
        # One job at a time: a new one would replace the uncollected clip.
        self.create_button.setEnabled(not pending)
        if pending:
            self._show_info("มีคลิปที่สั่งไว้แล้ว กดรับคลิปที่ค้างอยู่ก่อน")

    def _on_done(self, path):
        self._running(False)
        self.last_clip = Path(path)
        self.play_button.setEnabled(True)
        seconds = providers.mp4_seconds(path)
        length = f" ยาว {seconds:.1f} วินาที" if seconds else ""
        self._show_info(f"คลิปเสร็จแล้ว{length}\n{path}", ok=True)

    def _on_failed(self, message, _keep):
        self._running(False)
        self._show_error(message)

    def _on_stopped(self):
        self._running(False)
        if self.settings.get("pending"):
            self._show_info(
                "หยุดรอแล้ว คลิปยังสร้างต่อบนเว็บ กดรับคลิปที่ค้างอยู่ได้"
            )
        else:
            self._show_info("หยุดแล้ว")

    # ------------------------------------------------------------ status

    def _show(self, text, kind):
        self.status.setText(text)
        self.status.setProperty("kind", kind)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def _show_info(self, text, ok=False):
        self._show(text, "ok" if ok else "info")

    def _show_error(self, text):
        self._show(text.strip(), "error")

    @staticmethod
    def _open(path):
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def _open_folder(self):
        self.output.mkdir(parents=True, exist_ok=True)
        self._open(self.output)

    def closeEvent(self, event):
        self._save_key()
        self.stop_flag.set()
        event.accept()


STYLE = """
QWidget#central { background: #eef3fb; }
QWidget {
    color: #0b1f4b; font-size: 14px;
    font-family: "Segoe UI", "Leelawadee UI", "Tahoma";
}
QLabel, QCheckBox { background: transparent; }
QLabel#title { font-size: 24px; font-weight: 800; }
QLabel#hint { color: #42526f; font-size: 13px; }
QLabel#status {
    background: #dbe7ff; border-radius: 8px; padding: 8px 12px;
}
QLabel#status[kind="ok"] { background: #dcfce7; color: #14532d; }
QLabel#status[kind="error"] { background: #fee2e2; color: #991b1b; }
QFrame#card { background: white; border-radius: 12px; }
QLineEdit, QComboBox, QPlainTextEdit {
    background: white; border: 1px solid #b9c6de; border-radius: 8px;
    padding: 0 10px;
}
QPlainTextEdit { padding: 6px; }
QLineEdit, QComboBox { min-height: 36px; }
QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {
    border: 2px solid #1557e6;
}
QComboBox::drop-down { border: none; width: 26px; }
QComboBox QAbstractItemView {
    background: white; selection-background-color: #dbe7ff;
    selection-color: #0b1f4b;
}
QPushButton {
    background: white; border: 1px solid #b9c6de; border-radius: 8px;
    min-height: 36px; padding: 0 14px; font-weight: 700;
}
QPushButton:hover { border-color: #1557e6; }
QPushButton:disabled { color: #94a3b8; background: #f1f5f9; }
QPushButton#left {
    border-top-right-radius: 0; border-bottom-right-radius: 0;
}
QPushButton#right {
    border-top-left-radius: 0; border-bottom-left-radius: 0;
    border-left: none;
}
QPushButton#left:checked { background: #16a34a; color: white; }
QPushButton#right:checked { background: #1557e6; color: white; }
QPushButton#ratio { min-height: 48px; font-size: 13px; padding: 0 6px; }
QPushButton#ratio:checked { background: #0b1f4b; color: white; }
QPushButton#link {
    border: none; color: #1557e6; min-height: 24px; padding: 0 4px;
}
QPushButton#primary {
    background: #1557e6; color: white; border: none; min-height: 48px;
    font-size: 16px;
}
QPushButton#primary:hover { background: #0f46c0; }
QPushButton#primary:disabled { background: #8aa5dd; color: white; }
"""
