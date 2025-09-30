from __future__ import annotations

import os
from io import BytesIO

from PIL import Image, ImageDraw

# Ensure project root is on sys.path when running this script directly
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from imagegen import render_quest_complete_banner


def make_dummy_avatar(size: int = 256) -> Image.Image:
    img = Image.new("RGBA", (size, size), (60, 35, 100, 255))
    d = ImageDraw.Draw(img)
    d.ellipse((8, 8, size - 8, size - 8), outline=(200, 170, 255, 255), width=6)
    d.text((size // 3, size // 3), "AV", fill=(255, 255, 255, 255))
    return img


def main() -> None:
    os.makedirs("out", exist_ok=True)
    avatar = make_dummy_avatar(256)
    img_bytes: BytesIO = render_quest_complete_banner(
        background_path="assets/quest.png",
        username="Quest Tester",
        quest_text="Daily: Send 10 Messages",
        rewards_text="+25 XP  +1 Point",
        avatar_image=avatar,
        size=(1280, 420),
    )
    with open("out/quest_test.png", "wb") as f:
        f.write(img_bytes.getvalue())
    print("Wrote out/quest_test.png")


if __name__ == "__main__":
    main()


