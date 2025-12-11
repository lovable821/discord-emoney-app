from __future__ import annotations

from io import BytesIO
import os
from typing import Optional, Tuple

try:
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
except Exception:  # Pillow may not be installed in some environments
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore
    ImageFont = None  # type: ignore
    ImageFilter = None  # type: ignore


def _load_font(size: int) -> "ImageFont.FreeTypeFont":  # type: ignore
    """Best-effort font loader with sensible fallbacks.

    We avoid depending on a particular font existing on the host by trying
    a few common ones and falling back to the default bitmap font.
    """
    if ImageFont is None:
        raise RuntimeError("Pillow is not installed; run `pip install pillow`")

    candidates = [
        "assets/font/comicbd.ttf",
        "assets/font/arial.ttf",
        "assets/font/Inter-SemiBold.ttf",
        "assets/font/Inter-Bold.ttf",
        "comicbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ]
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _circle_crop(im: "Image.Image") -> "Image.Image":  # type: ignore
    if Image is None:
        raise RuntimeError("Pillow is not installed; run `pip install pillow`")
    size = min(im.width, im.height)
    im = im.resize((size, size))
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    d.ellipse((0, 0, size, size), fill=255)
    out = Image.new("RGBA", (size, size))
    out.paste(im, (0, 0), mask)
    return out


def render_quest_complete_banner(
    background_path: str,
    username: str,
    quest_type: str,
    quest_text: str,
    rewards_text: str,
    avatar_image: Optional["Image.Image"],  # type: ignore
    success_count: Optional[int] = None,
    size: Tuple[int, int] = (1280, 420),
) -> BytesIO:
    """Render a premium-looking quest completion banner.

    Returns a PNG image in-memory as BytesIO ready to send to Discord.
    """
    if Image is None:
        raise RuntimeError("Pillow is not installed; run `pip install pillow`")

    width, height = size
    try:
        bg = Image.open(background_path).convert("RGBA").resize((width, height))
    except Exception:
        bg = Image.new("RGBA", (width, height), (24, 22, 35, 255))

    # Soft vignette for depth
    vignette = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    vdraw = ImageDraw.Draw(vignette)
    for r in range(0, int(max(width, height) * 0.9), 12):
        # Increase alpha gradually up to 120
        denom = max(1, int(max(width, height) * 0.9))
        alpha = int(120 * (r / denom))
        if alpha > 120:
            alpha = 120
        vdraw.ellipse(
            (width // 2 - r, height // 2 - r, width // 2 + r, height // 2 + r),
            outline=(0, 0, 0, alpha),
            width=6,
        )
    bg = Image.alpha_composite(bg, vignette)

    draw = ImageDraw.Draw(bg)

    # High-contrast inner panel: keep banner as border, black rounded rectangle inside
    margin = 24
    panel_rect = (margin, margin, width - margin, height - margin)
    accent = (173, 135, 255, 255)
    # Slight shadow
    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    s = ImageDraw.Draw(shadow)
    s.rounded_rectangle(panel_rect, radius=28, fill=(0, 0, 0, 190))
    shadow = shadow.filter(ImageFilter.GaussianBlur(radius=6))
    bg = Image.alpha_composite(bg, shadow)
    # Solid panel with outline
    draw.rounded_rectangle(panel_rect, radius=26, fill=(8, 8, 12, 245), outline=accent, width=2)

    # Fonts
    title_font = _load_font(64)
    sub_font = _load_font(40)
    small_font = _load_font(26)

    # Title
    title = f"{quest_type.upper()} QUEST COMPLETED"
    try:
        bbox = draw.textbbox((0, 0), title, font=title_font)
        title_w, title_h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    except Exception:
        title_w, title_h = title_font.getsize(title)  # type: ignore[attr-defined]
    title_pos = ((width - title_w) / 2, margin + 6)
    # Glow
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.text(title_pos, title, font=title_font, fill=(173, 135, 255, 255))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=6))
    bg = Image.alpha_composite(bg, glow)
    draw = ImageDraw.Draw(bg)
    draw.text(title_pos, title, fill=(255, 255, 255, 235), font=title_font, stroke_width=3, stroke_fill=(20, 12, 28, 200),) 

    # Left content block
    content_x = margin + 20
    # Avatar
    if avatar_image is not None:
        try:
            av = _circle_crop(avatar_image.convert("RGBA")).resize((180, 180), Image.LANCZOS)
            bg.paste(av, (content_x, int(height * 0.32)), av)
        except Exception:
            pass

    # Texts
    name_x = content_x + 210
    name_y = margin + 120
    draw.text((name_x, name_y), username, fill=(255, 255, 255, 240), font=sub_font, stroke_width=3, stroke_fill=(20, 12, 28, 200),) 
    draw.text((name_x, name_y + 80), quest_text, fill=(215, 200, 255, 230), font=sub_font, stroke_width=3, stroke_fill=(20, 12, 28, 200))

    # Optional: success channel message count pill under quest text
    # if success_count is not None:
    #     count_text = f"Success Msgs: {success_count}"
    #     try:
    #         cb = draw.textbbox((0, 0), count_text, font=small_font)
    #         cw, ch = cb[2] - cb[0], cb[3] - cb[1]
    #     except Exception:
    #         cw, ch = small_font.getsize(count_text)  # type: ignore[attr-defined]
    #     pad_x, pad_y = 14, 6
    #     pill_w, pill_h = cw + pad_x * 2, ch + pad_y * 2
    #     pill_img = Image.new("RGBA", (pill_w, pill_h), (0, 0, 0, 0))
    #     p = ImageDraw.Draw(pill_img)
    #     p.rounded_rectangle((0, 0, pill_w, pill_h), radius=14, fill=(50, 32, 92, 190), outline=(173, 135, 255, 220), width=2)
    #     p.text((pad_x, pad_y), count_text, fill=(235, 228, 255, 240), font=small_font, stroke_width=3, stroke_fill=(20, 12, 28, 200))
    #     bg.paste(pill_img, (name_x, name_y + 96), pill_img)

    # Reward pill on right
    pill_w, pill_h = 360, 64
    pill_x, pill_y = width - pill_w - margin - 20, margin + 120
    pill = Image.new("RGBA", (pill_w, pill_h), (0, 0, 0, 0))
    pdraw = ImageDraw.Draw(pill)
    pdraw.rounded_rectangle((0, 0, pill_w, pill_h), radius=22, fill=(82, 48, 132, 200), outline=(173, 135, 255, 255), width=2)
    pdraw.text((18, 6), rewards_text, fill=(255, 255, 255, 240), font=sub_font, stroke_width=3, stroke_fill=(20, 12, 28, 200),) 
    bg.paste(pill, (pill_x, pill_y), pill)

    # Footer nudge
    footer = "Keep the streak alive!"
    try:
        fb = draw.textbbox((0, 0), footer, font=small_font)
        fw, fh = fb[2] - fb[0], fb[3] - fb[1]
    except Exception:
        fw, fh = small_font.getsize(footer)  # type: ignore[attr-defined]
    draw.text(((width - fw) / 2, height - fh - margin + 2), footer, fill=(200, 190, 230, 220), font=small_font, stroke_width=3, stroke_fill=(20, 12, 28, 200),) 

    # Output
    out = BytesIO()
    bg.convert("RGBA").save(out, format="PNG")
    out.seek(0)
    return out


def render_level_up_banner(
    background_path: str,
    username: str,
    new_level: int,
    avatar_image: Optional["Image.Image"],  # type: ignore
    badge_slots: Optional[list[Optional[str]]] = None,
    unlocked_flags: Optional[list[bool]] = None,
    size: Tuple[int, int] = (1280, 512),
) -> BytesIO:
    """Render a level-up banner using a provided background."""
    if Image is None:
        raise RuntimeError("Pillow is not installed; run `pip install pillow`")

    width, height = size
    # Start with a fully transparent canvas
    bg = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    # Optionally blend a faint background image for subtle context
    try:
        base = Image.open(background_path).convert("RGBA").resize((width, height))
        # Reduce background opacity to keep the banner airy and easy to read
        alpha = Image.new("L", (width, height), color=140)  # ~55% opacity
        base.putalpha(alpha)
        bg = Image.alpha_composite(Image.new("RGBA", (width, height), (0, 0, 0, 0)), base)
    except Exception:
        pass

    draw = ImageDraw.Draw(bg)

    # Scale all layout values from a 420px baseline height so the design adapts to size
    baseline_h = 420
    scale = max(0.5, height / baseline_h)

    # Fonts (scaled)
    title_font = _load_font(max(48, int(84 * scale)))
    sub_font = _load_font(max(24, int(40 * scale)))
    small_font = _load_font(max(18, int(28 * scale)))

    # Title
    title = "LEVEL UP"
    try:
        bbox = draw.textbbox((0, 0), title, font=title_font)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    except Exception:
        tw, th = title_font.getsize(title)  # type: ignore[attr-defined]
    title_pos = ((width - tw) / 2, int(30 * scale))
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.text(title_pos, title, font=title_font, fill=(173, 135, 255, 180))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(2, int(5 * scale))))
    bg = Image.alpha_composite(bg, glow)
    draw = ImageDraw.Draw(bg)
    draw.text(title_pos, title, fill=(255, 255, 255, 225), font=title_font)

    # Avatar and user info
    left_x = int(72 * scale)
    if avatar_image is not None:
        try:
            av_size = max(120, int(190 * scale))
            av = _circle_crop(avatar_image.convert("RGBA")).resize((av_size, av_size), Image.LANCZOS)
            # Soft outer glow behind avatar for readability on transparent bg
            glow_size = av_size + max(16, int(28 * scale))
            glow_img = Image.new("RGBA", (glow_size, glow_size), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow_img)
            gd.ellipse((0, 0, glow_size, glow_size), fill=(0, 0, 0, 80))
            glow_img = glow_img.filter(ImageFilter.GaussianBlur(radius=max(8, int(12 * scale))))
            bg.paste(glow_img, (left_x - (glow_size - av_size) // 2, int(height * 0.36) - (glow_size - av_size) // 2), glow_img)
            bg.paste(av, (left_x, int(height * 0.36)), av)
        except Exception:
            pass

    name_x = left_x + max(160, int(220 * scale))
    name_y = int(height * 0.40)
    # High-contrast username and level text with subtle stroke so it stays readable on bright BG
    draw.text(
        (name_x, name_y),
        username,
        fill=(255, 255, 255, 242),
        font=sub_font,
        stroke_width=2,
        stroke_fill=(20, 12, 28, 180),
    )
    draw.text(
        (name_x, name_y + 54),
        f"Reached Level {new_level}",
        fill=(255, 245, 255, 242),
        font=sub_font,
        stroke_width=3,
        stroke_fill=(20, 12, 28, 200),
    )

    # Optional badges area (mirrors profile order). Draw up to 5 slots on right.
    if badge_slots is not None:
        cols = 3
        slot_size = max(40, int(64 * scale))
        gap = max(14, int(26 * scale))
        start_x = width - (cols * slot_size + (cols - 1) * gap) - int(72 * scale)
        start_y = int(height * 0.40)
        for i in range(5):
            row = i // cols
            col = i % cols
            x = start_x + col * (slot_size + gap)
            y = start_y + row * (slot_size + gap)
            # If second row has only 2 items, center them
            if row == 1 and i >= 3:
                # shift to center two items under three
                x = start_x + (slot_size + gap) // 2 + (i - 3) * (slot_size + gap)
            # Draw placeholder for empty
            slot_rect = (x, y, x + slot_size, y + slot_size)
            path = badge_slots[i] if i < len(badge_slots) else None
            if path and os.path.exists(path):
                try:
                    b = Image.open(path).convert("RGBA").resize((slot_size, slot_size), Image.LANCZOS)
                    # If unlocked_flags is provided and false for this index, gray it out like profile
                    is_unlocked = True
                    if unlocked_flags is not None and i < len(unlocked_flags):
                        is_unlocked = bool(unlocked_flags[i])
                    if not is_unlocked:
                        r, g, bch, a = b.split()
                        gray = Image.merge("RGB", (r, g, bch)).convert("L")
                        b = Image.merge("RGBA", (gray, gray, gray, a))
                    # Subtle shadow for readability
                    sh = Image.new("RGBA", (slot_size + 8, slot_size + 8), (0, 0, 0, 0))
                    sd = ImageDraw.Draw(sh)
                    sd.ellipse((4, 4, slot_size + 4, slot_size + 4), fill=(0, 0, 0, 70))
                    sh = sh.filter(ImageFilter.GaussianBlur(radius=max(3, int(5 * scale))))
                    bg.paste(sh, (x - 4, y - 4), sh)
                    bg.paste(b, (x, y), b)
                except Exception:
                    d = ImageDraw.Draw(bg)
                    d.ellipse(slot_rect, fill=(80, 80, 120, 80), outline=(120, 100, 160, 100), width=2)
            else:
                d = ImageDraw.Draw(bg)
                d.ellipse(slot_rect, fill=(80, 80, 120, 80), outline=(120, 100, 160, 100), width=2)

    # Output
    out = BytesIO()
    bg.convert("RGBA").save(out, format="PNG")
    out.seek(0)
    return out


