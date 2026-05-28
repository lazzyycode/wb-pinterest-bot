from dataclasses import dataclass
from typing import Optional
import requests
from logger import get_logger

logger = get_logger("wb_parser")

WB_SEARCH_URL = (
    "https://search.wb.ru/exactmatch/ru/common/v9/search"
    "?query={query}&resultset=catalog&limit=100&sort=newly"
)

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

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}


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


def fetch_new_products(brand_name: str, limit: int = 100) -> list[WBProduct]:
    url = WB_SEARCH_URL.format(query=requests.utils.quote(brand_name))
    logger.info("Запрашиваем WB: brand=%s", brand_name)

    try:
        response = requests.get(url, headers=HEADERS, timeout=10)
        response.raise_for_status()
    except requests.RequestException as exc:
        logger.error("Ошибка запроса к WB: %s", exc)
        return []

    try:
        data = response.json()
    except ValueError as exc:
        logger.error("Не удалось распарсить ответ WB: %s", exc)
        return []

    products_raw: Optional[list[dict]] = (
        data.get("data", {}).get("products") or []
    )
    if not products_raw:
        logger.warning("WB вернул пустой список товаров для бренда '%s'", brand_name)
        return []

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

    logger.info("Найдено %d товаров для бренда '%s'", len(products), brand_name)
    return products
