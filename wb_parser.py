from dataclasses import dataclass
from typing import Optional
import json
import os
import time
import random
import requests
from logger import get_logger

logger = get_logger("wb_parser")

WB_SEARCH_URL = "https://search.wb.ru/exactmatch/ru/common/v9/search"
WB_CATALOG_URL = "https://catalog.wb.ru/brands/v2/catalog"
WB_BRANDS_URL = "https://static-basket-01.wb.ru/vol0/data/brands-names-sorted.txt"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "ru-RU,ru;q=0.9",
    "Referer": "https://www.wildberries.ru/",
}

# Таблица basket_num по vol согласно документации WB CDN
_BASKET_RANGES: list[tuple[int, int, int]] = [
    (0,   143,  1),
    (144, 287,  2),
    (288, 431,  3),
    (432, 719,  4),
    (720, 1007, 5),
    (1008, 1061, 6),
    (1062, 1115, 7),
    (1116, 1169, 8),
    (1170, 1313, 9),
    (1314, 1457, 10),
    (1458, 1601, 11),
    (1602, 1745, 12),
    (1746, 1889, 13),
    (1890, 2033, 14),
    (2034, 2177, 15),
    (2178, 2321, 16),
    (2322, 2465, 17),
    (2466, 2609, 18),
    (2610, 2753, 19),
    (2754, 2897, 20),
    (2898, 3041, 21),
    (3042, 3185, 22),
    (3186, 3329, 23),
    (3330, 3473, 24),
    (3474, 3617, 25),
    (3618, 99999, 26),
]

_brand_id_cache: dict[str, Optional[int]] = {}


@dataclass
class WBProduct:
    nm_id: int
    name: str
    price: float
    brand: str
    image_url: str
    card_url: str


def _get_basket_num(vol: int) -> int:
    for lo, hi, basket in _BASKET_RANGES:
        if lo <= vol <= hi:
            return basket
    return 1


def _build_image_url(nm_id: int) -> str:
    vol = nm_id // 100000
    part = nm_id // 1000
    basket = _get_basket_num(vol)
    return (
        f"https://basket-{basket:02d}.wbbasket.ru"
        f"/vol{vol}/part{part}/{nm_id}/images/big/1.webp"
    )


def _build_card_url(nm_id: int) -> str:
    return f"https://www.wildberries.ru/catalog/{nm_id}/detail.aspx"


def _mock_products(brand_name: str) -> list[dict]:
    test_file = os.path.join(os.path.dirname(__file__), "test_products.json")
    if os.path.exists(test_file):
        with open(test_file, encoding="utf-8") as f:
            return json.load(f)
    return [
        {"id": 12345678, "name": "Платье летнее льняное", "priceU": 249000, "brand": brand_name},
        {"id": 12345679, "name": "Блуза шёлковая", "priceU": 189000, "brand": brand_name},
        {"id": 12345680, "name": "Юбка миди", "priceU": 159000, "brand": brand_name},
    ]


def _parse_products(products_raw: list[dict], brand_name: str, limit: int) -> list[WBProduct]:
    products: list[WBProduct] = []
    for item in products_raw[:limit]:
        nm_id: Optional[int] = item.get("id")
        if not nm_id:
            continue
        price_u: int = item.get("priceU", 0)
        price = round(price_u / 100, 2) if price_u else 0.0
        products.append(
            WBProduct(
                nm_id=nm_id,
                name=item.get("name", "Товар без названия"),
                price=price,
                brand=item.get("brand", brand_name),
                image_url=_build_image_url(nm_id),
                card_url=_build_card_url(nm_id),
            )
        )
    return products


def _fetch_brand_id(brand_name: str) -> Optional[int]:
    key = brand_name.lower()
    if key in _brand_id_cache:
        return _brand_id_cache[key]

    try:
        response = requests.get(WB_BRANDS_URL, headers=HEADERS, timeout=15)
        response.raise_for_status()
        for line in response.text.splitlines():
            parts = line.strip().split(";", 1)
            if len(parts) == 2:
                bid, bname = parts
                if bname.strip().lower() == key:
                    brand_id = int(bid.strip())
                    _brand_id_cache[key] = brand_id
                    return brand_id
    except (requests.RequestException, ValueError) as exc:
        logger.error("Ошибка получения brand_id для '%s': %s", brand_name, exc)

    _brand_id_cache[key] = None
    return None


def _fetch_via_search(brand_name: str) -> Optional[list[dict]]:
    """None означает что все 3 попытки вернули 429."""
    params = {
        "query": brand_name,
        "resultset": "catalog",
        "limit": 100,
        "sort": "newly",
        "suppressSpellcheck": "false",
        "lang": "ru",
    }

    for attempt in range(1, 4):
        time.sleep(random.uniform(1.5, 3.5))
        try:
            response = requests.get(WB_SEARCH_URL, params=params, headers=HEADERS, timeout=10)
        except requests.RequestException as exc:
            logger.error("Ошибка запроса к WB search: %s", exc)
            return []

        if response.status_code == 429:
            wait = random.uniform(5, 10)
            logger.warning("429 Too Many Requests search (попытка %d/3), ждём %.1f сек", attempt, wait)
            time.sleep(wait)
            if attempt == 3:
                return None
            continue

        try:
            response.raise_for_status()
            data = response.json()
        except (requests.HTTPError, ValueError) as exc:
            logger.error("Ошибка обработки ответа WB search: %s", exc)
            return []

        return data.get("data", {}).get("products") or []

    return None


def _fetch_via_catalog(brand_name: str) -> Optional[list[dict]]:
    """None означает что brand_id не найден или все 3 попытки вернули 429."""
    brand_id = _fetch_brand_id(brand_name)
    if brand_id is None:
        logger.error("Не удалось получить brand_id для '%s'", brand_name)
        return None

    params = {
        "appType": 1,
        "curr": "rub",
        "dest": -1257786,
        "sort": "newly",
        "limit": 100,
        "brand": brand_id,
    }

    for attempt in range(1, 4):
        time.sleep(random.uniform(1.5, 3.5))
        try:
            response = requests.get(WB_CATALOG_URL, params=params, headers=HEADERS, timeout=10)
        except requests.RequestException as exc:
            logger.error("Ошибка запроса к WB catalog: %s", exc)
            return None

        if response.status_code == 429:
            wait = random.uniform(5, 10)
            logger.warning("429 Too Many Requests catalog (попытка %d/3), ждём %.1f сек", attempt, wait)
            time.sleep(wait)
            if attempt == 3:
                return None
            continue

        try:
            response.raise_for_status()
            data = response.json()
        except (requests.HTTPError, ValueError) as exc:
            logger.error("Ошибка обработки ответа WB catalog: %s", exc)
            return None

        return data.get("data", {}).get("products") or []

    return None


def fetch_new_products(brand_name: str, limit: int = 100) -> list[WBProduct]:
    logger.info("Запрашиваем WB: brand=%s", brand_name)

    products_raw = _fetch_via_search(brand_name)

    if products_raw is not None:
        logger.info("✅ Данные получены через search endpoint")
    else:
        logger.warning("⚠️ search endpoint недоступен, пробуем catalog endpoint")
        products_raw = _fetch_via_catalog(brand_name)

        if products_raw is not None:
            logger.info("✅ Данные получены через catalog endpoint")
        else:
            logger.warning("⚠️ WB недоступен, используем mock-данные для демонстрации")
            products_raw = _mock_products(brand_name)

    if not products_raw:
        logger.warning("WB вернул пустой список товаров для бренда '%s'", brand_name)
        return []

    products = _parse_products(products_raw, brand_name, limit)
    logger.info("Найдено %d товаров для бренда '%s'", len(products), brand_name)
    return products
