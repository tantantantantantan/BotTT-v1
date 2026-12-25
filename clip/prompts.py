"""Starter prompts. {name} and {detail} come from the form; the customer can
edit the finished text freely."""

DEFAULT_NAME = "the product"

# (label, prompt)
TEMPLATES = [
    (
        "โชว์สินค้า",
        "Professional product commercial of {name}. {detail} "
        "The product stands on a clean studio table, the camera slowly "
        "orbits around it, soft key light with gentle reflections, sharp "
        "focus on the texture, premium advertising style, smooth motion, "
        "no text on screen.",
    ),
    (
        "ใช้งานจริง / ไลฟ์สไตล์",
        "Lifestyle advertisement of a person happily using {name} in a "
        "bright modern home. {detail} Natural sunlight, handheld camera, "
        "close-up of the product in use, warm authentic mood, realistic, "
        "no text on screen.",
    ),
    (
        "อาหารและเครื่องดื่ม",
        "Appetizing close-up food commercial of {name}. {detail} Steam and "
        "fresh ingredients, slow motion, shallow depth of field, warm "
        "restaurant lighting, the camera pushes in slowly, realistic, "
        "no text on screen.",
    ),
    (
        "แฟชั่นและความงาม",
        "Fashion and beauty commercial featuring {name}. {detail} Elegant "
        "studio with a soft pastel background, graceful slow motion, "
        "detailed close-ups, glossy magazine lighting, realistic, "
        "no text on screen.",
    ),
    (
        "สถานที่ / ที่พัก / ร้าน",
        "Cinematic walkthrough of {name}. {detail} Smooth gliding camera, "
        "golden hour light, wide angle, inviting atmosphere, realistic, "
        "no text on screen.",
    ),
    (
        "การ์ตูนเล่าเรื่อง",
        "Colorful 3D animated short scene about {name}. {detail} Cute "
        "expressive characters, playful movement, soft lighting, one "
        "continuous shot, no text on screen.",
    ),
    ("เขียนเอง", ""),
]


def build(index, name="", detail="", picture=False):
    text = TEMPLATES[index][1]
    detail = " ".join(detail.split())
    if detail:
        detail = detail[0].upper() + detail[1:]
        if detail[-1] not in ".!?":
            detail += "."
    # Plain replacement, so braces typed by the customer are harmless.
    text = text.replace("{name}", "\0").replace("{detail}", detail)
    text = text.replace("\0", " ".join(name.split()) or DEFAULT_NAME)
    if picture and text:
        text += " Keep the product exactly as it looks in the picture."
    return " ".join(text.split())
