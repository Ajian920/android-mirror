"""Generate the application icon (development helper, requires Pillow)."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
ASSETS.mkdir(exist_ok=True)

SIZE = 512


def lerp(a: int, b: int, t: float) -> int:
    return int(a + (b - a) * t)


def gradient_box(size: int) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    pixels = image.load()
    top = (124, 92, 252)
    bottom = (43, 217, 232)
    for y in range(size):
        t = y / max(1, size - 1)
        color = (lerp(top[0], bottom[0], t), lerp(top[1], bottom[1], t), lerp(top[2], bottom[2], t), 255)
        for x in range(size):
            pixels[x, y] = color
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((18, 18, size - 18, size - 18), radius=118, fill=255)
    image.putalpha(mask)
    return image


def build_icon(size: int = SIZE) -> Image.Image:
    image = gradient_box(size)
    # Soft highlight in the upper-left.
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse((-140, -190, 360, 260), fill=(255, 255, 255, 60))
    glow = glow.filter(ImageFilter.GaussianBlur(55))
    glow.putalpha(glow.getchannel("A").point(lambda a: int(a * 0.55)))
    image.alpha_composite(glow)

    draw = ImageDraw.Draw(image)
    white = (255, 255, 255, 255)
    white_soft = (255, 255, 255, 215)
    ink = (6, 39, 48, 255)

    # Smartphone outline.
    phone = (212, 104, 398, 408)
    draw.rounded_rectangle(phone, radius=36, outline=white, width=18)
    draw.rounded_rectangle((232, 132, 378, 354), radius=18, outline=white_soft, width=9)
    draw.ellipse((294, 372, 316, 394), fill=white)
    draw.line((269, 121, 341, 121), fill=ink, width=6)

    # Cast signal arcs from the lower-left corner.
    origin = (118, 402)
    for radius, width in ((108, 16), (72, 16), (38, 16)):
        draw.arc(
            (origin[0] - radius, origin[1] - radius, origin[0] + radius, origin[1] + radius),
            start=270,
            end=360,
            fill=white,
            width=width,
        )
    draw.ellipse((104, 388, 132, 416), fill=white)

    # Accent chip line at the bottom.
    draw.rounded_rectangle((118, 446, 394, 462), radius=8, fill=(255, 255, 255, 90))
    return image


def main() -> None:
    base = build_icon()
    for name, size in (
        ("icon.png", 512),
        ("icon-256.png", 256),
        ("icon-128.png", 128),
        ("icon-64.png", 64),
        ("icon-44.png", 44),
        ("icon-40.png", 40),
        ("icon-32.png", 32),
        ("icon-16.png", 16),
    ):
        base.resize((size, size), Image.Resampling.LANCZOS).save(ASSETS / name)
    base.resize((256, 256), Image.Resampling.LANCZOS).save(
        ASSETS / "icon.ico",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print("icons written to", ASSETS)


if __name__ == "__main__":
    main()
