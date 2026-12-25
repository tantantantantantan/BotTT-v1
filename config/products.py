"""Every program sold with the shared license system.

`id` is signed into each license, so never change it after the first sale.
"""
from dataclasses import dataclass

from config.app_info import APP_NAME, APP_VERSION


@dataclass(frozen=True)
class Product:
    key: str
    id: str
    name: str
    label: str  # Thai name on the seller's button
    version: str
    exe: str
    license_file: str

    @property
    def zip_name(self):
        return f"{self.exe}_v{self.version}.zip"


CLIP = Product(
    key="clip",
    id="AIClipMaker",
    name="AI Clip Maker",
    label="สร้างคลิป AI",
    version="1.0.0",
    exe="AIClipMaker",
    license_file="license_clip.json",
)
TICKET = Product(
    key="ticket",
    id="TicketAssistantHybrid",
    name=APP_NAME,
    label="ช่วยกดบัตร",
    version=APP_VERSION,
    exe="TicketAssistant",
    license_file="license.json",
)
PRODUCTS = (CLIP, TICKET)


def by_id(product_id):
    return next((p for p in PRODUCTS if p.id == product_id), None)
