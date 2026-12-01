"""Конвертация тяжёлых PNG в WebP. Запуск: python scripts/convert_static_images.py (внутри web-контейнера)."""

from pathlib import Path

from PIL import Image

IMAGES = Path(__file__).resolve().parent.parent / 'static' / 'images'

# (исходник, результат, макс. ширина, макс. высота)
CONVERSIONS = [
    ('logo-new-year.png', 'logo-new-year.webp', None, 240),
    ('logo.png', 'logo.webp', None, 240),
    ('kitchen_main.png', 'kitchen_main.webp', 1200, None),
    ('hero-banner.png', 'hero-banner.webp', 1920, None),
    ('house_icon.png', 'house_icon.webp', 140, None),
    ('vacuum_cleaner.png', 'vacuum_cleaner.webp', 110, None),
]


def convert(src_name: str, dst_name: str, width: int | None, height: int | None) -> None:
    src = IMAGES / src_name
    dst = IMAGES / dst_name
    with Image.open(src) as img:
        if img.mode not in ('RGB', 'RGBA'):
            img = img.convert('RGBA')
        ratio = (width / img.width) if width else (height / img.height)
        size = (max(1, int(img.width * ratio)), max(1, int(img.height * ratio)))
        img = img.resize(size, Image.LANCZOS)
        img.save(dst, 'WEBP', quality=85, method=6)
    print(f'{src_name}: {src.stat().st_size // 1024} KB -> {dst_name}: {dst.stat().st_size // 1024} KB {size}')


def main() -> None:
    for src_name, dst_name, width, height in CONVERSIONS:
        convert(src_name, dst_name, width, height)


if __name__ == '__main__':
    main()
