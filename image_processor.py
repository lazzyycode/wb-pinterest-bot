import io
import os
import tempfile
from pathlib import Path
from typing import Optional

import requests

from logger import get_logger

logger = get_logger("image_processor")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
}

OVERLAY_HEIGHT = 60          # px высота белой полоски
FONT_SIZE = 28               # px размер шрифта цены
FONT_COLOR = (30, 30, 30)    # почти чёрный
STRIPE_COLOR = (255, 255, 255, 230)  # белая полупрозрачная


def _download_image(url: str) -> Optional[bytes]:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        resp.raise_for_status()
        return resp.content
    except requests.RequestException as exc:
        logger.warning("Не удалось скачать изображение %s: %s", url, exc)
        return None


def _add_price_overlay(image_bytes: bytes, price: float) -> Optional[bytes]:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        logger.warning("Pillow не установлен, overlay пропускается")
        return None

    try:
        img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
        width, height = img.size

        overlay = Image.new("RGBA", (width, OVERLAY_HEIGHT), STRIPE_COLOR)
        draw = ImageDraw.Draw(overlay)

        price_text = f"{price:,.0f} ₽".replace(",", " ")

        font: ImageFont.ImageFont | ImageFont.FreeTypeFont
        try:
            # Пробуем системные шрифты по приоритету
            font_candidates = [
                "arial.ttf",
                "Arial.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                "/System/Library/Fonts/Helvetica.ttc",
            ]
            font = None  # type: ignore[assignment]
            for candidate in font_candidates:
                if Path(candidate).exists() or not Path(candidate).is_absolute():
                    try:
                        font = ImageFont.truetype(candidate, FONT_SIZE)
                        break
                    except (IOError, OSError):
                        continue
            if font is None:
                font = ImageFont.load_default()
        except Exception:
            font = ImageFont.load_default()

        bbox = draw.textbbox((0, 0), price_text, font=font)
        text_w = bbox[2] - bbox[0]
        text_h = bbox[3] - bbox[1]
        x = (width - text_w) // 2
        y = (OVERLAY_HEIGHT - text_h) // 2

        draw.text((x, y), price_text, fill=FONT_COLOR, font=font)

        result = img.copy()
        result.paste(overlay, (0, height - OVERLAY_HEIGHT), overlay)
        result = result.convert("RGB")

        buf = io.BytesIO()
        result.save(buf, format="JPEG", quality=90)
        return buf.getvalue()

    except Exception as exc:
        logger.warning("Ошибка при наложении overlay: %s", exc)
        return None


def process_product_image(
    image_url: str,
    price: float,
) -> tuple[Optional[str], Optional[str]]:
    """
    Возвращает (tmp_file_path, None) если удалось скачать и обработать,
    или (None, image_url) если нужно использовать прямой URL как fallback.
    """
    image_bytes = _download_image(image_url)
    if image_bytes is None:
        logger.info("Fallback: будем использовать image_url напрямую")
        return None, image_url

    processed = _add_price_overlay(image_bytes, price)
    if processed is None:
        logger.info("Overlay не применён, постим оригинальное фото через URL")
        return None, image_url

    try:
        tmp = tempfile.NamedTemporaryFile(
            suffix=".jpg", delete=False, prefix="wb_pin_"
        )
        tmp.write(processed)
        tmp.close()
        logger.debug("Обработанное фото сохранено во временный файл: %s", tmp.name)
        return tmp.name, None
    except OSError as exc:
        logger.warning("Не удалось сохранить временный файл: %s", exc)
        return None, image_url


def cleanup_tmp_file(path: Optional[str]) -> None:
    if path and os.path.exists(path):
        try:
            os.remove(path)
        except OSError:
            pass
