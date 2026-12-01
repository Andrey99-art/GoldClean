"""Сжатие загружаемых изображений: телефоны присылают PNG/JPEG по 5-10 МБ."""

from pathlib import Path

from PIL import Image

MAX_UPLOAD_SIZE = 1600
WEBP_QUALITY = 82


def to_webp(path: str, quality: int = WEBP_QUALITY) -> str:
    """Уменьшает до 1600px и сохраняет рядом .webp; возвращает путь к результату.

    GIF не трогаем — анимация потерялась бы. Вызывать только при создании/по команде,
    повторное пережатие уже сжатого файла теряет качество.
    """
    source = Path(path)
    with Image.open(source) as img:
        if img.format == 'GIF':
            return str(source)
        if img.mode not in ('RGB', 'RGBA'):
            img = img.convert('RGBA')
        img.thumbnail((MAX_UPLOAD_SIZE, MAX_UPLOAD_SIZE))
        target = source.with_suffix('.webp')
        img.save(target, 'WEBP', quality=quality, method=6)
    return str(target)
