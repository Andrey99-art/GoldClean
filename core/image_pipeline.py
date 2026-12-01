"""Сжатие загружаемых изображений: оригиналы с телефона весят по 5-10 МБ."""

from PIL import Image

MAX_UPLOAD_SIZE = 1600
JPEG_QUALITY = 85


def compress_image(path: str) -> None:
    """Уменьшает картинку до 1600px по длинной стороне, не меняя формат."""
    with Image.open(path) as img:
        fmt = img.format
        if fmt == 'GIF':
            return  # анимацию не трогаем
        img.thumbnail((MAX_UPLOAD_SIZE, MAX_UPLOAD_SIZE))
        if fmt == 'JPEG':
            img.save(path, format=fmt, quality=JPEG_QUALITY, optimize=True)
        else:
            img.save(path, format=fmt, optimize=True)
