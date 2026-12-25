"""Starter prompts, written shot by shot like a real product review.

{name} and {detail} come from the form; the customer can edit the finished
text freely. Every template has shots for a 10 second clip; a 5 second clip
uses the ones marked as short.
"""
from dataclasses import dataclass, field

DEFAULT_NAME = "the product"
DEFAULT_SPEECH = "ตัวนี้น่าสนใจมาก มาดูกันใกล้ๆ เลย"

PRESENTER = (
    "a friendly Thai woman in her late twenties, casual outfit, natural "
    "expressions"
)
PHONE_LOOK = (
    "Filmed handheld on a smartphone in a bright, lived-in Thai home, "
    "natural daylight, real skin texture, honest and energetic mood."
)


@dataclass
class Template:
    label: str
    intro: str
    look: str = ""
    # (seconds in a 10 s clip, seconds in a 5 s clip or 0 to skip, action)
    shots: list = field(default_factory=list)
    voice: str = "She says in natural spoken Thai, lips in sync"


TEMPLATES = [
    Template(
        "รีวิวสินค้า (มีคนรีวิว)",
        f"Social media product review of {{name}} by {PRESENTER}. {{detail}}",
        PHONE_LOOK,
        [
            (2, 2, "Medium close-up. She looks straight into the camera and "
                   "quickly lifts the product into frame, excited."),
            (3, 0, "Cut to an extreme close-up of her hands holding the "
                   "product, a thumb pointing at the front label."),
            (3, 2, "Cut to her using the product for its real purpose in "
                   "daily life, seen from the side."),
            (2, 1, "Back to the medium close-up. She holds the product next "
                   "to her face, smiles, nods and points at it."),
        ],
    ),
    Template(
        "แกะกล่อง",
        "First-person unboxing video of {name}. {detail}",
        PHONE_LOOK,
        [
            (2, 1, "Top-down view of a plain parcel on a wooden table, hands "
                   "slide it into frame and open the flaps."),
            (3, 2, "Close-up, the hands lift the product out of the soft "
                   "packing paper and turn its front to the camera."),
            (3, 0, "Macro view gliding over the label, the material and the "
                   "small details, a finger pointing them out."),
            (2, 2, "The product stands on the table beside the open box, a "
                   "hand gives a thumbs up."),
        ],
        voice="A friendly young Thai woman says off screen, in natural Thai",
    ),
    Template(
        "สาธิตวิธีใช้",
        "Clear how-to-use demonstration of {name}, only the hands are "
        "visible. {detail}",
        "Tidy home counter, soft window light, crisp close-ups, quick clean "
        "cuts between the steps.",
        [
            (2, 1, "A hand places the product in the centre of the frame."),
            (3, 2, "Close-up of the hands opening and preparing it."),
            (3, 2, "Close-up of the product being used step by step for its "
                   "real purpose."),
            (2, 0, "The hands set the product down, front label facing the "
                   "camera."),
        ],
        voice="A friendly young Thai woman says off screen, in natural Thai",
    ),
    Template(
        "เล่าปัญหา แล้วแนะนำสินค้า",
        f"Short relatable story that introduces {{name}}, with {PRESENTER}. "
        "{detail}",
        PHONE_LOOK,
        [
            (3, 1, "She faces a small everyday problem this product is made "
                   "for, sighs and looks at the camera."),
            (2, 1, "Quick cut. She notices the product, picks it up and her "
                   "face lights up."),
            (3, 2, "Close-up, then a wider view of her using the product for "
                   "its real purpose."),
            (2, 1, "She relaxes, smiles and shows the product to the "
                   "camera."),
        ],
    ),
    Template(
        "รีวิวอาหาร / เครื่องดื่ม",
        f"Mouth-watering food review of {{name}} by {PRESENTER}. {{detail}}",
        "Cosy cafe table, warm light, shallow depth of field, lively pace.",
        [
            (2, 1, "She slides the food or drink toward the camera with wide "
                   "eyes."),
            (3, 2, "Macro close-up of the texture as it is opened, poured, "
                   "pulled apart or scooped, in slow motion."),
            (3, 2, "She takes the first taste, pauses, then reacts with "
                   "delight."),
            (2, 0, "She holds it up beside her face and points at it."),
        ],
    ),
    Template(
        "รีวิวแฟชั่น / ความงาม",
        f"Beauty and fashion review of {{name}} by {PRESENTER}. {{detail}}",
        "Bright bedroom with a mirror, soft flattering daylight, stylish and "
        "natural.",
        [
            (2, 1, "She shows the product close to the camera, then pulls it "
                   "back."),
            (3, 2, "Close-up of her applying it or putting it on."),
            (3, 2, "She turns in front of the mirror, the camera moves around "
                   "her to show the look."),
            (2, 0, "She poses with the product and smiles at the camera."),
        ],
    ),
    Template(
        "โฆษณาสินค้า (ไม่มีคน)",
        "High-energy cinematic commercial of {name}. {detail}",
        "Studio set with a background colour that matches the product, "
        "dramatic rim light, fast rhythmic cuts.",
        [
            (2, 1, "The product drops into frame in slow motion and lands "
                   "with a small burst of dust and light."),
            (3, 1, "Macro shot sweeping along the label and the surface as a "
                   "light streak passes over it."),
            (3, 2, "Its key ingredients or matching props fly in and swirl "
                   "around the product."),
            (2, 1, "Everything settles into a bold hero shot, the camera "
                   "pushes in."),
        ],
        voice="",
    ),
    Template(
        "รีวิวร้าน / สถานที่",
        f"Travel vlog style visit to {{name}} with {PRESENTER}. {{detail}}",
        "Handheld selfie and point-of-view shots, golden hour light, lively "
        "pace.",
        [
            (2, 1, "Selfie shot, she walks in and waves at the camera."),
            (3, 2, "Point of view, gliding through the place."),
            (3, 1, "Close-ups of its best details, then her delighted face."),
            (2, 1, "Wide shot of her in the place with open arms."),
        ],
    ),
    Template("เขียนเอง", ""),
]


def build(index, name="", detail="", picture="", seconds=10, speech="",
          sound=True):
    """picture: "" for none, "reference", or "first" when the service can
    only use it as the opening frame."""
    template = TEMPLATES[index]
    if not template.intro:
        return ""
    detail = " ".join(detail.split())
    if detail:
        detail = detail[0].upper() + detail[1:]
        if detail[-1] not in ".!?":
            detail += "."
    # Plain replacement, so braces typed by the customer are harmless.
    intro = template.intro.replace("{name}", "\0").replace("{detail}", detail)
    intro = intro.replace("\0", " ".join(name.split()) or DEFAULT_NAME)
    lines = [" ".join(intro.split()), template.look]
    if picture == "first":
        lines.append(
            "The opening picture is only a quick product shot: cut away from "
            "it within the first half second."
        )
    start = 0
    for long, short, action in template.shots:
        length = short if seconds <= 5 else long
        if length:
            lines.append(f"[{start}-{start + length}s] {action}")
            start += length
    speech = " ".join(speech.split()).replace('"', "'")
    if not sound:
        lines.append("Nobody speaks.")
    elif template.voice and speech:
        lines.append(
            f'{template.voice}: "{speech}" '
            "Light background music."
        )
    elif template.voice:
        lines.append("Nobody speaks. Upbeat light background music.")
    else:
        lines.append("No voice. Punchy music and sound effects on the cuts.")
    if picture:
        lines.append(
            "The product must keep the exact shape, colours and label of the "
            "supplied picture, at its real size in the hand."
        )
    lines.append("No subtitles, captions or added text on screen.")
    return "\n".join(lines)
