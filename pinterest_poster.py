import json
from typing import Optional
import requests
import config
from logger import get_logger

logger = get_logger("pinterest_poster")

PINS_URL = "https://api.pinterest.com/v5/pins"


class PinterestPoster:
    def __init__(self, access_token: str, board_id: str) -> None:
        self.board_id = board_id
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            }
        )

    def _build_description(self, name: str, price: float) -> str:
        price_str = f"{price:,.0f}".replace(",", " ")
        return (
            f"{name}\n"
            f"💰 Цена: {price_str} ₽\n"
            f"🛍 Купить на Wildberries"
        )

    def post_pin_via_url(
        self,
        name: str,
        price: float,
        image_url: str,
        card_url: str,
    ) -> Optional[str]:
        payload = {
            "board_id": self.board_id,
            "title": name[:100],
            "description": self._build_description(name, price),
            "link": card_url,
            "media_source": {
                "source_type": "image_url",
                "url": image_url,
            },
        }

        try:
            resp = self.session.post(PINS_URL, json=payload, timeout=10)
            resp.raise_for_status()
            pin_data = resp.json()
            pin_id: str = pin_data.get("id", "unknown")
            logger.info(
                "Пин создан через URL: id=%s, товар='%s'", pin_id, name
            )
            return pin_id
        except requests.HTTPError as exc:
            logger.error(
                "HTTP ошибка при создании пина (URL): %s — %s",
                exc.response.status_code,
                exc.response.text[:300],
            )
            return None
        except requests.RequestException as exc:
            logger.error("Сетевая ошибка при создании пина: %s", exc)
            return None

    def post_pin_via_file(
        self,
        name: str,
        price: float,
        image_path: str,
        card_url: str,
    ) -> Optional[str]:
        # При загрузке файла Content-Type НЕ должен быть application/json
        headers_override = {
            "Authorization": self.session.headers["Authorization"],
        }

        # Pinterest v5 поддерживает загрузку изображения через media upload endpoint.
        # Более простой способ — сначала загрузить изображение, получить media_id,
        # затем создать пин с source_type="image_id".
        media_id = self._upload_media(image_path, headers_override)
        if media_id is None:
            logger.warning(
                "Не удалось загрузить медиафайл, переключаемся на URL fallback"
            )
            return None

        payload = {
            "board_id": self.board_id,
            "title": name[:100],
            "description": self._build_description(name, price),
            "link": card_url,
            "media_source": {
                "source_type": "image_id",
                "media_id": media_id,
            },
        }

        try:
            resp = self.session.post(PINS_URL, json=payload, timeout=10)
            resp.raise_for_status()
            pin_data = resp.json()
            pin_id: str = pin_data.get("id", "unknown")
            logger.info(
                "Пин создан через файл: id=%s, товар='%s'", pin_id, name
            )
            return pin_id
        except requests.HTTPError as exc:
            logger.error(
                "HTTP ошибка при создании пина (file): %s — %s",
                exc.response.status_code,
                exc.response.text[:300],
            )
            return None
        except requests.RequestException as exc:
            logger.error("Сетевая ошибка при создании пина (file): %s", exc)
            return None

    def _upload_media(
        self, image_path: str, headers: dict
    ) -> Optional[str]:
        """Загружает изображение через Pinterest Media Upload API и возвращает media_id."""
        upload_url = "https://api.pinterest.com/v5/media"

        # Шаг 1: зарегистрировать загрузку
        try:
            reg_resp = requests.post(
                upload_url,
                headers={**headers, "Content-Type": "application/json"},
                json={"media_type": "image"},
                timeout=10,
            )
            reg_resp.raise_for_status()
            reg_data = reg_resp.json()
        except requests.RequestException as exc:
            logger.error("Ошибка регистрации медиазагрузки: %s", exc)
            return None

        media_id: str = reg_data.get("media_id", "")
        upload_parameters: dict = reg_data.get("upload_parameters", {})
        upload_url_s3: str = reg_data.get("upload_url", "")

        if not media_id or not upload_url_s3:
            logger.error(
                "Pinterest не вернул media_id или upload_url: %s", reg_data
            )
            return None

        # Шаг 2: загрузить файл в S3 по pre-signed URL
        try:
            with open(image_path, "rb") as f:
                files = {"file": ("image.jpg", f, "image/jpeg")}
                upload_resp = requests.post(
                    upload_url_s3,
                    data=upload_parameters,
                    files=files,
                    timeout=30,
                )
                # S3 возвращает 204 при успехе
                if upload_resp.status_code not in (200, 204):
                    logger.error(
                        "Ошибка загрузки в S3: статус %s", upload_resp.status_code
                    )
                    return None
        except (OSError, requests.RequestException) as exc:
            logger.error("Ошибка при загрузке файла в S3: %s", exc)
            return None

        logger.debug("Медиафайл загружен, media_id=%s", media_id)
        return media_id

    def post_pin(
        self,
        name: str,
        price: float,
        image_path: Optional[str],
        image_url: Optional[str],
        card_url: str,
    ) -> Optional[str]:
        """Главный метод: постит пин через файл или URL (fallback)."""
        if config.DRY_RUN:
            payload = {
                "board_id": self.board_id,
                "title": name[:100],
                "description": self._build_description(name, price),
                "link": card_url,
                "media_source": {
                    "source_type": "image_url",
                    "url": image_url,
                },
            }
            logger.info(
                "DRY RUN — пин НЕ отправлен. Payload: %s",
                json.dumps(payload, ensure_ascii=False, indent=2),
            )
            return "dry-run-fake-id"

        if image_path:
            pin_id = self.post_pin_via_file(name, price, image_path, card_url)
            if pin_id:
                return pin_id
            # Fallback на URL если загрузка файла не удалась
            logger.info("Fallback: постим через image_url")

        if image_url:
            return self.post_pin_via_url(name, price, image_url, card_url)

        logger.error("Нет ни файла, ни URL для пина '%s'", name)
        return None
