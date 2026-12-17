"""Gera os assets de marca (logo web, ícones PWA, apple-touch-icon e favicon) a partir de logo.png."""
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "logo.png"
PUBLIC = ROOT / "frontend" / "public"
ICONS = PUBLIC / "icons"
ICONS.mkdir(parents=True, exist_ok=True)


def load_clean() -> Image.Image:
    im = Image.open(SOURCE).convert("RGBA")
    alpha = im.getchannel("A").point(lambda v: 0 if v < 8 else v)
    im.putalpha(alpha)

    # Recorta a área útil (ignorando fringe/speckles de baixa opacidade)
    strong = im.getchannel("A").point(lambda v: 255 if v > 180 else 0)
    bbox = strong.getbbox()
    if bbox:
        im = im.crop(bbox)

    # Centraliza num quadrado transparente
    side = max(im.width, im.height)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(im, ((side - im.width) // 2, (side - im.height) // 2), im)
    return square


def sample_color(square: Image.Image, fx: float, fy: float) -> tuple[int, int, int]:
    """Procura um pixel opaco próximo de (fx, fy) em fração do tamanho."""
    w, h = square.size
    cx, cy = int(w * fx), int(h * fy)
    for step in range(0, max(w, h) // 4, 4):
        for dx, dy in ((0, 0), (step, 0), (-step, 0), (0, step), (0, -step)):
            x, y = cx + dx, cy + dy
            if 0 <= x < w and 0 <= y < h:
                r, g, b, a = square.getpixel((x, y))
                if a > 200:
                    return (r, g, b)
    return (20, 122, 84)


def gradient_background(square: Image.Image, size: int) -> Image.Image:
    top = sample_color(square, 0.5, 0.1)
    bottom = sample_color(square, 0.5, 0.9)
    left = sample_color(square, 0.1, 0.5)
    right = sample_color(square, 0.9, 0.5)

    def avg(a: tuple[int, int, int], b: tuple[int, int, int]) -> tuple[int, int, int]:
        return tuple((a[i] + b[i]) // 2 for i in range(3))  # type: ignore[return-value]

    # 2x2 com cores aproximadas dos cantos -> resize bicúbico cria gradiente suave
    corners = Image.new("RGB", (2, 2))
    corners.putpixel((0, 0), avg(top, left))
    corners.putpixel((1, 0), avg(top, right))
    corners.putpixel((0, 1), avg(bottom, left))
    corners.putpixel((1, 1), avg(bottom, right))
    return corners.resize((size, size), Image.BICUBIC).convert("RGBA")


def full_bleed_icon(square: Image.Image, size: int, logo_scale: float = 0.8) -> Image.Image:
    bg = gradient_background(square, size)
    inner = int(size * logo_scale)
    logo = square.resize((inner, inner), Image.LANCZOS)
    bg.paste(logo, ((size - inner) // 2, (size - inner) // 2), logo)
    return bg


def save(img: Image.Image, path: Path, **kwargs) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, format="PNG", optimize=True, **kwargs)
    print(path.relative_to(ROOT), img.size)


def main() -> None:
    square = load_clean()
    print("source square:", square.size)

    # Logo web otimizado (usado no header, login, chat)
    logo_web = square.resize((512, 512), Image.LANCZOS)
    save(logo_web, PUBLIC / "logo.png")

    # Ícones PWA "any" (cantos transparentes, o próprio squircle do logo)
    save(square.resize((192, 192), Image.LANCZOS), ICONS / "icon-192.png")
    save(square.resize((512, 512), Image.LANCZOS), ICONS / "icon-512.png")

    # Ícones maskable e apple-touch (fundo preenchido, logo centralizado na área segura)
    save(full_bleed_icon(square, 192, 0.8), ICONS / "icon-maskable-192.png")
    save(full_bleed_icon(square, 512, 0.8), ICONS / "icon-maskable-512.png")
    save(full_bleed_icon(square, 180, 0.84), ICONS / "apple-touch-icon.png")

    # Favicon multi-tamanho
    fav = square.resize((64, 64), Image.LANCZOS)
    fav_path = PUBLIC / "favicon.ico"
    fav.save(fav_path, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64)])
    print(fav_path.relative_to(ROOT), "ico")


if __name__ == "__main__":
    main()
