"""Gera os ícones PNG do PWA a partir do mesmo desenho do logo.svg."""
from pathlib import Path
from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "frontend" / "public" / "icons"
OUT.mkdir(parents=True, exist_ok=True)

C1 = (0x2A, 0x9A, 0x72)  # #2A9A72
C2 = (0x16, 0x62, 0x4C)  # #16624C
WHITE = (255, 255, 255)
MINT = (0xD9, 0xF3, 0xE8)


def gradient(size: int) -> Image.Image:
    small = 64
    img = Image.new("RGB", (small, small))
    px = img.load()
    for y in range(small):
        for x in range(small):
            t = (x + y) / (2 * (small - 1))
            px[x, y] = tuple(round(C1[i] + (C2[i] - C1[i]) * t) for i in range(3))
    return img.resize((size, size), Image.LANCZOS).convert("RGBA")


def render(size: int, *, rounded: bool, content_scale: float = 1.0, background_fill: bool = True) -> Image.Image:
    ss = 4
    s = size * ss

    bg = gradient(size)

    layer = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    def tx(x: float) -> float:
        return (32 + (x - 32) * content_scale) * s / 64

    def ty(y: float) -> float:
        return (32 + (y - 32) * content_scale) * s / 64

    def rect(x: float, y: float, w: float, h: float, r: float, color: tuple, alpha: int = 255) -> None:
        x0, y0 = tx(x), ty(y)
        x1, y1 = tx(x + w), ty(y + h)
        d.rounded_rectangle([x0, y0, x1, y1], radius=tx(r) - tx(0), fill=color + (alpha,))

    # baseline
    rect(17, 39, 30, 2.5, 1.25, WHITE, 72)
    # bars
    rect(20.5, 30, 4.2, 11.5, 2.1, WHITE, 235)
    rect(29.9, 24, 4.2, 17.5, 2.1, WHITE, 235)
    rect(39.3, 18, 4.2, 23.5, 2.1, WHITE, 255)
    # arrow (top-right of tallest bar)
    arrow = [
        (tx(37.8), ty(18.2)),
        (tx(44.0), ty(18.2)),
        (tx(44.0), ty(24.4)),
    ]
    width = max(1, round((2.2 * content_scale) * s / 64))
    d.line(arrow, fill=MINT + (255,), width=width, joint="curve")
    for p in (arrow[0], arrow[2]):
        r = width / 2
        d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=MINT + (255,))
    # dot
    r = tx(1.7) - tx(0)
    cx, cy = tx(22.6), ty(26.8)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=MINT + (255,))

    shapes = layer.resize((size, size), Image.LANCZOS)
    if not background_fill:
        out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    else:
        out = bg.copy()
    out.alpha_composite(shapes)

    if rounded:
        mask = Image.new("L", (size * ss, size * ss), 0)
        md = ImageDraw.Draw(mask)
        rad = round(18 * size * ss / 64)
        md.rounded_rectangle([0, 0, size * ss - 1, size * ss - 1], radius=rad, fill=255)
        mask = mask.resize((size, size), Image.LANCZOS)
        out.putalpha(mask)

    return out


def save(name: str, img: Image.Image) -> None:
    path = OUT / name
    img.save(path, format="PNG", optimize=True)
    print(name, img.size)


save("icon-192.png", render(192, rounded=True))
save("icon-512.png", render(512, rounded=True))
save("icon-maskable-192.png", render(192, rounded=False, content_scale=0.78))
save("icon-maskable-512.png", render(512, rounded=False, content_scale=0.78))
save("apple-touch-icon.png", render(180, rounded=False, content_scale=0.84))
