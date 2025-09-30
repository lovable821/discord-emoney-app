from __future__ import annotations

import os
from io import BytesIO

from PIL import Image, ImageDraw

# Ensure project root on sys.path
import sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from imagegen import render_level_up_banner


def make_dummy_avatar(size: int = 256) -> Image.Image:
    img = Image.new("RGBA", (size, size), (45, 30, 90, 255))
    d = ImageDraw.Draw(img)
    d.ellipse((6, 6, size - 6, size - 6), outline=(220, 180, 255, 255), width=6)
    d.text((size // 3, size // 3), "AV", fill=(255, 255, 255, 255))
    return img


def main() -> None:
    os.makedirs("out", exist_ok=True)
    avatar = make_dummy_avatar(256)
    img_bytes: BytesIO = render_level_up_banner(
        background_path="assets/levelup.png",
        username="Level Tester",
        new_level=6,
        avatar_image=avatar,
        size=(1280, 420),
    )
    with open("out/levelup_test.png", "wb") as f:
        f.write(img_bytes.getvalue())
    print("Wrote out/levelup_test.png")


if __name__ == "__main__":
    main()


