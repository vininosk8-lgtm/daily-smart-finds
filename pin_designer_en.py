"""Clean, editorial, high-CTR 1000x1500 (2:3) Pinterest Static Pin generator (3 distinct uncluttered layouts)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from config import BRAND_NAME, OUTPUT_DIR

PIN_W, PIN_H = 1000, 1500
CREAM = (250, 246, 240)
IVORY = (247, 243, 236)
INK = (28, 25, 23)
MUTED = (105, 97, 92)
TERRACOTTA = (224, 90, 43)
GOLD = (212, 162, 62)
WHITE = (255, 255, 255)


def _load_font(size: int, bold: bool = True, serif: bool = False) -> Any:
    if serif:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf",
            "C:/Windows/Fonts/georgiab.ttf" if bold else "C:/Windows/Fonts/georgia.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
            "C:/Windows/Fonts/segoeuib.ttf" if bold else "C:/Windows/Fonts/segoeui.ttf",
        ]
    for p in candidates:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _cover_crop(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    im = img.convert("RGB")
    w, h = im.size
    tr = target_w / target_h
    if w / h > tr:
        new_h = target_h
        new_w = int(new_h * (w / h))
    else:
        new_w = target_w
        new_h = int(new_w * (h / w))
    im = im.resize((max(new_w, target_w), max(new_h, target_h)), Image.Resampling.LANCZOS)
    x0 = (im.width - target_w) // 2
    y0 = (im.height - target_h) // 2
    return im.crop((x0, y0, x0 + target_w, y0 + target_h))


def _wrap_text(text: str, font: Any, max_width: int, max_lines: int = 2) -> list[str]:
    words = text.split()
    if not words:
        return []
    tmp = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    lines: list[str] = []
    cur = words[0]
    for w in words[1:]:
        test = f"{cur} {w}"
        if tmp.textlength(test, font=font) <= max_width:
            cur = test
        else:
            lines.append(cur)
            cur = w
            if len(lines) >= max_lines - 1:
                break
    remaining_idx = sum(len(ln.split()) for ln in lines)
    rest = " ".join(words[remaining_idx:])
    if rest:
        # Trim gracefully if still wider than max_width
        while tmp.textlength(rest, font=font) > max_width and " " in rest:
            rest = rest.rsplit(" ", 1)[0]
        lines.append(rest)
    return lines[:max_lines]


def _rounded_image(img: Image.Image, radius: int) -> Image.Image:
    im = img.convert("RGBA")
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.width, im.height), radius=radius, fill=255)
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    out.paste(im, (0, 0), mask)
    return out


def _design_pin_1_editorial_header(
    photo: Image.Image,
    headline: str,
    category: str,
    rating_text: str,
    price_badge: str,
) -> Image.Image:
    """Layout 1: Clean magazine top banner (22%) + 78% untouched sunlit photo + single minimalist price pill."""
    canvas = Image.new("RGBA", (PIN_W, PIN_H), CREAM + (255,))
    header_h = 330
    hero = _cover_crop(photo, PIN_W, PIN_H - header_h).convert("RGBA")
    canvas.paste(hero, (0, header_h))

    draw = ImageDraw.Draw(canvas)
    cat_font = _load_font(22, bold=True)
    head_font = _load_font(48, bold=True, serif=True)
    pill_font = _load_font(26, bold=True)

    # Subtle category eyebrow
    eyebrow = f"{category.upper()}  •  AMAZON FIND"
    draw.text((PIN_W // 2, 68), eyebrow, font=cat_font, fill=TERRACOTTA, anchor="mm")

    # Clean 2-line serif editorial headline
    lines = _wrap_text(headline, head_font, PIN_W - 120, max_lines=2)
    start_y = 148 if len(lines) == 2 else 178
    for i, ln in enumerate(lines):
        draw.text((PIN_W // 2, start_y + i * 62), ln, font=head_font, fill=INK, anchor="mm")

    # Thin subtle accent divider line
    draw.rounded_rectangle((PIN_W // 2 - 48, 286, PIN_W // 2 + 48, 291), radius=3, fill=TERRACOTTA)

    # Single understated floating pill in bottom-right corner
    tag_txt = f"★ {rating_text}  •  Amazon Find"
    bbox = draw.textbbox((0, 0), tag_txt, font=pill_font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    px1, py1 = PIN_W - 44, PIN_H - 44
    px0, py0 = px1 - tw - 52, py1 - th - 30
    pill = Image.new("RGBA", (PIN_W, PIN_H), (0, 0, 0, 0))
    ImageDraw.Draw(pill).rounded_rectangle((px0, py0, px1, py1), radius=(py1 - py0) // 2, fill=(250, 246, 240, 238))
    canvas.alpha_composite(pill)
    ImageDraw.Draw(canvas).text(((px0 + px1) // 2, (py0 + py1) // 2), tag_txt, font=pill_font, fill=INK, anchor="mm")

    return canvas.convert("RGB")


def _design_pin_2_airy_glass_card(
    photo: Image.Image,
    headline: str,
    rating_text: str,
    reviews_text: str,
    price_badge: str,
) -> Image.Image:
    """Layout 2: 100% full-bleed candid hero photo + airy frosted-cream floating card at bottom."""
    canvas = _cover_crop(photo, PIN_W, PIN_H).convert("RGBA")

    # Soft bottom fade for legibility without darkening the main subject
    fade = Image.new("RGBA", (PIN_W, PIN_H), (0, 0, 0, 0))
    fd = ImageDraw.Draw(fade)
    for y in range(PIN_H - 460, PIN_H):
        a = int(135 * ((y - (PIN_H - 460)) / 460.0) ** 1.7)
        fd.line([(0, y), (PIN_W, y)], fill=(18, 15, 14, a))
    canvas.alpha_composite(fade)

    # Frosted cream floating card
    card_w, card_h = 870, 290
    cx0, cy0 = (PIN_W - card_w) // 2, PIN_H - card_h - 58
    card_layer = Image.new("RGBA", (PIN_W, PIN_H), (0, 0, 0, 0))
    ImageDraw.Draw(card_layer).rounded_rectangle(
        (cx0, cy0, cx0 + card_w, cy0 + card_h),
        radius=34,
        fill=(252, 249, 244, 238),
    )
    canvas.alpha_composite(card_layer)

    draw = ImageDraw.Draw(canvas)
    head_font = _load_font(42, bold=True)
    sub_font = _load_font(25, bold=False)
    cta_font = _load_font(25, bold=True)

    lines = _wrap_text(headline, head_font, card_w - 84, max_lines=2)
    top_y = cy0 + (62 if len(lines) == 2 else 82)
    for i, ln in enumerate(lines):
        draw.text((PIN_W // 2, top_y + i * 52), ln, font=head_font, fill=INK, anchor="mm")

    sub_parts = [f"★ {rating_text}", reviews_text, "Amazon US"]
    draw.text((PIN_W // 2, cy0 + 178), "  •  ".join(sub_parts), font=sub_font, fill=MUTED, anchor="mm")

    # Clean minimal terracotta pill CTA
    cta_w, cta_h = 310, 54
    bx0, by0 = (PIN_W - cta_w) // 2, cy0 + card_h - cta_h - 28
    draw.rounded_rectangle((bx0, by0, bx0 + cta_w, by0 + cta_h), radius=27, fill=TERRACOTTA)
    draw.text((PIN_W // 2, by0 + cta_h // 2), "View on Amazon  →", font=cta_font, fill=WHITE, anchor="mm")

    return canvas.convert("RGB")


def _design_pin_3_framed_showcase(
    photo: Image.Image,
    headline: str,
    rating_text: str,
    reviews_text: str,
    price_badge: str,
) -> Image.Image:
    """Layout 3: Luxury Pinterest look — generous warm ivory frame + rounded hero photo + crisp minimalist caption."""
    canvas = Image.new("RGBA", (PIN_W, PIN_H), IVORY + (255,))
    draw = ImageDraw.Draw(canvas)

    head_font = _load_font(46, bold=True, serif=True)
    meta_font = _load_font(25, bold=True)
    brand_font = _load_font(20, bold=True)

    # Top crisp headline with generous breathing room
    lines = _wrap_text(headline, head_font, PIN_W - 130, max_lines=2)
    start_y = 92 if len(lines) == 2 else 122
    for i, ln in enumerate(lines):
        draw.text((PIN_W // 2, start_y + i * 58), ln, font=head_font, fill=INK, anchor="mm")

    # Soft shadow + rounded hero photo in center
    fw, fh = 860, 1020
    fx, fy = (PIN_W - fw) // 2, 240
    shadow = Image.new("RGBA", (PIN_W, PIN_H), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((fx + 6, fy + 16, fx + fw + 6, fy + fh + 16), radius=38, fill=(28, 22, 18, 38))
    shadow = shadow.filter(ImageFilter.GaussianBlur(18))
    canvas.alpha_composite(shadow)

    rounded_hero = _rounded_image(_cover_crop(photo, fw, fh), radius=36)
    canvas.alpha_composite(rounded_hero, (fx, fy))

    # Minimalist footer metadata
    draw = ImageDraw.Draw(canvas)
    meta_parts = [f"★ {rating_text}  •  {reviews_text}", "Amazon US"]
    draw.text((PIN_W // 2, fy + fh + 74), "   •   ".join(meta_parts), font=meta_font, fill=INK, anchor="mm")
    draw.text((PIN_W // 2, fy + fh + 124), BRAND_NAME.upper(), font=brand_font, fill=TERRACOTTA, anchor="mm")

    return canvas.convert("RGB")


def create_static_pins(
    product: dict[str, Any],
    script: dict[str, Any],
    scenes: list[Image.Image],
) -> list[Path]:
    """Generates 3 distinct, clean 1000x1500 Pinterest Static Pins (saved as crisp JPEGs)."""
    pid = re.sub(r"[^a-zA-Z0-9_-]", "", str(product.get("id") or "find"))
    if not scenes:
        scenes = [Image.new("RGB", (PIN_W, PIN_H), CREAM)]

    # Ensure 3 images (cycling gracefully if fewer generated)
    imgs = [scenes[i % len(scenes)] for i in range(3)]
    variants = script.get("pin_variants") or []

    def _headline(i: int) -> str:
        if i < len(variants) and variants[i].get("image_headline"):
            return str(variants[i]["image_headline"]).strip()
        return str(script.get("short_name") or product.get("title") or "Clever Amazon Find")

    category = str(product.get("category") or "Smart Finds")
    rating_text = str(script.get("rating_text") or "4.6")
    reviews_text = str(script.get("reviews_text") or "Top Rated")
    price_badge = str(script.get("price_badge") or "On Amazon")

    renders = [
        _design_pin_1_editorial_header(imgs[0], _headline(0), category, rating_text, price_badge),
        _design_pin_2_airy_glass_card(imgs[1], _headline(1), rating_text, reviews_text, price_badge),
        _design_pin_3_framed_showcase(imgs[2], _headline(2), rating_text, reviews_text, price_badge),
    ]

    paths: list[Path] = []
    for idx, im in enumerate(renders, start=1):
        out_p = OUTPUT_DIR / f"pin_{pid}_v{idx}.jpg"
        im.save(out_p, format="JPEG", quality=93, optimize=True)
        paths.append(out_p)
        print(f"[pin_designer_en] Static Pin #{idx}/3 ready ({PIN_W}x{PIN_H}): {out_p.name}")
    return paths


def create_listicle_pin(
    slug: str,
    eyebrow: str,
    headline: str,
    subtitle: str,
    hero_images: list[Image.Image],
) -> Path:
    """
    Creates an ultra-high-CTR 1000x1500 (2:3) Listicle Guide Pin pointing to our own verified GitHub Pages guide!
    Uses a clean 2x2 editorial collage (if >=2 photos) or crisp framed hero photo + bold numbered listicle title.
    """
    canvas = Image.new("RGBA", (PIN_W, PIN_H), CREAM + (255,))
    draw = ImageDraw.Draw(canvas)

    eye_font = _load_font(23, bold=True)
    head_font = _load_font(52, bold=True, serif=True)
    sub_font = _load_font(26, bold=False)
    cta_font = _load_font(26, bold=True)
    brand_font = _load_font(20, bold=True)

    # Top editorial zone
    draw.text((PIN_W // 2, 68), eyebrow.upper(), font=eye_font, fill=TERRACOTTA, anchor="mm")
    lines = _wrap_text(headline, head_font, PIN_W - 110, max_lines=3)
    y_cursor = 140
    for ln in lines:
        draw.text((PIN_W // 2, y_cursor), ln, font=head_font, fill=INK, anchor="mm")
        y_cursor += 64

    draw.text((PIN_W // 2, y_cursor + 12), subtitle[:58], font=sub_font, fill=MUTED, anchor="mm")

    # Visual showcase zone (clean grid or single hero)
    grid_top = max(y_cursor + 56, 360)
    grid_bottom = 1310
    grid_h = grid_bottom - grid_top
    pad_x = 58
    grid_w = PIN_W - pad_x * 2

    imgs = [im.convert("RGB") for im in hero_images if im is not None]
    if len(imgs) >= 4:
        gap = 18
        cw = (grid_w - gap) // 2
        ch = (grid_h - gap) // 2
        coords = [
            (pad_x, grid_top),
            (pad_x + cw + gap, grid_top),
            (pad_x, grid_top + ch + gap),
            (pad_x + cw + gap, grid_top + ch + gap),
        ]
        for im, (x, y) in zip(imgs[:4], coords):
            canvas.alpha_composite(_rounded_image(_cover_crop(im, cw, ch), radius=24), (x, y))
    elif len(imgs) >= 2:
        gap = 18
        ch = (grid_h - gap) // 2
        for idx, im in enumerate(imgs[:2]):
            y = grid_top + idx * (ch + gap)
            canvas.alpha_composite(_rounded_image(_cover_crop(im, grid_w, ch), radius=28), (pad_x, y))
    elif imgs:
        canvas.alpha_composite(_rounded_image(_cover_crop(imgs[0], grid_w, grid_h), radius=30), (pad_x, grid_top))

    # Clean CTA button + Brand signature
    draw = ImageDraw.Draw(canvas)
    cta_w, cta_h = 380, 62
    bx0, by0 = (PIN_W - cta_w) // 2, 1344
    draw.rounded_rectangle((bx0, by0, bx0 + cta_w, by0 + cta_h), radius=31, fill=TERRACOTTA)
    draw.text((PIN_W // 2, by0 + cta_h // 2), "See the Full List  →", font=cta_font, fill=WHITE, anchor="mm")
    draw.text((PIN_W // 2, 1448), BRAND_NAME.upper() + "  •  CURATED GUIDE", font=brand_font, fill=MUTED, anchor="mm")

    out_p = OUTPUT_DIR / f"listicle_{slug}.jpg"
    canvas.convert("RGB").save(out_p, format="JPEG", quality=93, optimize=True)
    print(f"[pin_designer_en] Listicle Pin ready ({PIN_W}x{PIN_H}): {out_p.name}")
    return out_p
