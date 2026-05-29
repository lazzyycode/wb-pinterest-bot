import time
import schedule
from typing import Optional

from config import load_config, Config, DRY_RUN
from database import Database
from wb_parser import fetch_new_products, WBProduct
from image_processor import process_product_image, cleanup_tmp_file
from pinterest_poster import PinterestPoster
from logger import get_logger

logger = get_logger("main")

PAUSE_BETWEEN_PINS_SEC = 30


def process_product(
    product: WBProduct,
    poster: PinterestPoster,
    db: Database,
) -> bool:
    """Обрабатывает один товар: фото → пин → БД. Возвращает True при успехе."""
    logger.info(
        "Обработка товара: nm_id=%s, name='%s', price=%.0f₽",
        product.nm_id,
        product.name,
        product.price,
    )

    tmp_path: Optional[str] = None
    fallback_url: Optional[str] = None

    try:
        tmp_path, fallback_url = process_product_image(
            product.image_url, product.price
        )

        pin_id = poster.post_pin(
            name=product.name,
            price=product.price,
            image_path=tmp_path,
            image_url=fallback_url or product.image_url,
            card_url=product.card_url,
        )

        if pin_id is None:
            logger.error(
                "Не удалось создать пин для nm_id=%s", product.nm_id
            )
            return False

        db.mark_posted(product.nm_id)
        logger.info(
            "✓ Пин опубликован: nm_id=%s, pin_id=%s, name='%s'",
            product.nm_id,
            pin_id,
            product.name,
        )
        return True

    except Exception as exc:
        logger.error(
            "Неожиданная ошибка при обработке nm_id=%s: %s",
            product.nm_id,
            exc,
            exc_info=True,
        )
        return False

    finally:
        cleanup_tmp_file(tmp_path)


def run_posting_cycle(config: Config, db: Database, poster: PinterestPoster) -> None:
    logger.info("=== Запуск цикла постинга (brand='%s') ===", config.brand_name)

    products = fetch_new_products(config.brand_name)
    if not products:
        logger.info("Новых товаров не найдено, завершаем цикл")
        return

    new_products = [p for p in products if not db.is_posted(p.nm_id)]
    logger.info(
        "Новых (не запощенных) товаров: %d из %d",
        len(new_products),
        len(products),
    )

    if not new_products:
        logger.info("Все товары уже запощены")
        return

    to_post = new_products[: config.post_limit]
    logger.info("Будем постить: %d пинов (лимит %d)", len(to_post), config.post_limit)

    posted_count = 0
    for i, product in enumerate(to_post):
        success = process_product(product, poster, db)
        if success:
            posted_count += 1

        # Пауза между пинами, кроме последнего
        if i < len(to_post) - 1:
            logger.debug("Пауза %d сек между пинами...", PAUSE_BETWEEN_PINS_SEC)
            time.sleep(PAUSE_BETWEEN_PINS_SEC)

    logger.info(
        "=== Цикл завершён: опубликовано %d/%d пинов. Всего в БД: %d ===",
        posted_count,
        len(to_post),
        db.total_posted(),
    )


def main() -> None:
    logger.info("Запуск WB → Pinterest бота")
    if DRY_RUN:
        logger.warning("⚠️  DRY RUN MODE: пины не публикуются, только логирование")

    try:
        config = load_config()
    except ValueError as exc:
        logger.critical("Ошибка конфигурации: %s", exc)
        return

    logger.info(
        "Конфигурация загружена: brand='%s', interval=%dh, limit=%d",
        config.brand_name,
        config.check_interval_hours,
        config.post_limit,
    )

    db = Database(config.database_path)
    poster = PinterestPoster(
        access_token=config.pinterest_access_token,
        board_id=config.pinterest_board_id,
    )

    # Первый запуск сразу при старте
    run_posting_cycle(config, db, poster)

    # Расписание по интервалу
    schedule.every(config.check_interval_hours).hours.do(
        run_posting_cycle, config=config, db=db, poster=poster
    )

    logger.info(
        "Следующий запуск через %d ч. Ожидание...",
        config.check_interval_hours,
    )

    while True:
        schedule.run_pending()
        time.sleep(60)


if __name__ == "__main__":
    main()
