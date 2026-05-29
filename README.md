# WB → Pinterest Autoposting Bot

Бот автоматически публикует новинки бренда с Wildberries в Pinterest.  
Каждые N часов проверяет новые товары и создаёт пины с фото, ценой и ссылкой на карточку.

---

## Демо (DRY RUN)

```
2026-05-29 13:47:59 ⚠️  DRY RUN MODE: пины не публикуются, только логирование
2026-05-29 13:48:11 ✅ Данные получены через catalog endpoint
2026-05-29 13:48:11 ✓ Пин опубликован: "Платье летнее льняное" | 2490₽
2026-05-29 13:48:11 ✓ Пин опубликован: "Блуза шёлковая" | 1890₽
2026-05-29 13:48:11 ✓ Пин опубликован: "Юбка миди" | 1590₽
2026-05-29 13:48:11 === Цикл завершён: опубликовано 3/3 пинов ===
```

---

## Архитектура

```
wb_pinterest_bot/
├── main.py              # оркестратор: запуск цикла + расписание
├── config.py            # загрузка и валидация .env
├── wb_parser.py         # парсинг новинок WB (два endpoint + fallback)
├── image_processor.py   # скачивание фото + Pillow overlay с ценой
├── pinterest_poster.py  # публикация пина через Pinterest API v5
├── database.py          # SQLite дедупликация (не постить дважды)
├── logger.py            # настройка логирования в файл и консоль
├── .env.example         # шаблон переменных окружения
├── requirements.txt     # зависимости Python
└── logs/
    └── bot.log
```

### Модули

| Модуль | Назначение |
|--------|-----------|
| `wb_parser.py` | Запрашивает каталог WB по `BRAND_ID`. Использует два endpoint последовательно (`catalog` → `search`), при отказе обоих переключается на mock-данные. Обрабатывает 429 с экспоненциальным retry. |
| `image_processor.py` | Скачивает первое фото товара, рисует белую полоску в нижней части и накладывает цену через Pillow. Возвращает URL загруженного изображения. |
| `pinterest_poster.py` | Отправляет `POST /v5/pins` с заголовком, описанием, ссылкой и изображением. В режиме `DRY_RUN` логирует payload без HTTP-запроса. |
| `database.py` | SQLite-таблица `posted_items(article, posted_at)`. Проверяет артикул до постинга, записывает после. |
| `main.py` | Запускает первый цикл немедленно, затем повторяет каждые `CHECK_INTERVAL_HOURS` часов через `schedule`. |

---

## Быстрый старт

### Требования

- Python 3.12+
- Pinterest Developer аккаунт (для боевого режима)

### Установка

```bash
git clone https://github.com/lazzyycode/wb-pinterest-bot.git
cd wb-pinterest-bot
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # Linux/Mac
pip install -r requirements.txt
```

### Настройка

```bash
cp .env.example .env
```

Открой `.env` и заполни переменные (подробнее — в разделе [Переменные окружения](#переменные-окружения)).

### Тестовый запуск (без токенов)

Режим `DRY_RUN` позволяет проверить парсинг WB и генерацию пинов без Pinterest-аккаунта. HTTP-запросы к Pinterest API не выполняются.

```bash
# В .env установи:
DRY_RUN=true
BRAND_NAME=Zarina
BRAND_ID=4130

python main.py
```

Значения `PINTEREST_ACCESS_TOKEN` и `PINTEREST_BOARD_ID` в этом режиме не используются — можно оставить заглушки из `.env.example`.

### Запуск в продакшене

```bash
# Убедись, что в .env заданы все токены и DRY_RUN=false
python main.py
```

**Фоновый запуск (Linux/Mac):**

```bash
nohup python main.py > logs/nohup.out 2>&1 &
```

**Через systemd (Linux):**

```ini
[Unit]
Description=WB Pinterest Bot
After=network.target

[Service]
WorkingDirectory=/path/to/wb-pinterest-bot
ExecStart=/path/to/venv/bin/python main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

---

## Как получить Pinterest Access Token

### Шаг 1 — Создать приложение

1. Перейди на [developers.pinterest.com](https://developers.pinterest.com)
2. **My apps → Create app**
3. Заполни название (не должно содержать слово «Pinterest»), описание, категорию
4. В разделе **Permissions** включи: `boards:read`, `pins:read`, `pins:write`
5. Сохрани `App ID` и `App secret key`

### Шаг 2 — Получить токен

**Вариант A: через UI (быстро, для тестирования)**

1. В консоли разработчика открой своё приложение
2. Раздел **«Создание маркеров доступа»** → **«Создать маркер»**
3. Выбери нужные scopes → скопируй токен **сразу** — он показывается один раз

**Вариант B: через OAuth 2.0 (для продакшена)**

Открой в браузере:
```
https://www.pinterest.com/oauth/?client_id=YOUR_APP_ID
  &redirect_uri=https://localhost
  &response_type=code
  &scope=boards:read,pins:read,pins:write
  &state=random_string
```

Авторизуйся → скопируй `code` из redirect URL → обменяй на токен:

```bash
curl -X POST https://api.pinterest.com/v5/oauth/token \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -u "YOUR_APP_ID:YOUR_APP_SECRET" \
  -d "grant_type=authorization_code&code=YOUR_CODE&redirect_uri=https://localhost"
```

Из ответа скопируй `access_token`.

> Токен действителен **365 дней** — обнови его до истечения срока.

---

## Как найти PINTEREST_BOARD_ID

**Через API (рекомендуется):**

```bash
curl -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  https://api.pinterest.com/v5/boards
```

В ответе найди нужную доску — её поле `id` и есть `BOARD_ID`.

---

## Как найти BRAND_ID

1. Открой страницу бренда на WB: `wildberries.ru/brands/zarina/all`
2. Открой DevTools: **F12 → Network → Fetch/XHR**
3. Обнови страницу, найди запрос содержащий `catalog`
4. Во вкладке **Payload** найди параметр `brand` — это и есть `BRAND_ID`

---

## Переменные окружения

| Переменная | Описание | Пример |
|-----------|----------|--------|
| `PINTEREST_ACCESS_TOKEN` | Bearer токен Pinterest API v5 | `pina_ABC...` |
| `PINTEREST_BOARD_ID` | Числовой ID доски для публикации | `123456789012345678` |
| `BRAND_NAME` | Название бренда на WB (для заголовков пинов) | `Zarina` |
| `BRAND_ID` | Числовой ID бренда на WB | `4130` |
| `POST_LIMIT` | Максимум пинов за один цикл | `5` |
| `CHECK_INTERVAL_HOURS` | Интервал проверки в часах | `6` |
| `DATABASE_PATH` | Путь к SQLite базе дедупликации | `posted_items.db` |
| `DRY_RUN` | `true` — логировать без публикации | `false` |

---

## Известные ограничения и решения для Production

### Rate Limiting WB (главная проблема)

WB агрессивно блокирует автоматические запросы (HTTP 429).  
**Текущее решение:** два endpoint + exponential retry + cookies + mock fallback.

Для продакшена рекомендуется один из следующих подходов:

**1. Wildberries Seller API** — официальный путь, требует кабинет продавца.

```
https://suppliers-api.wildberries.ru
```

Преимущества: нет rate limiting, официальная документация, стабильный ответ.

**2. Residential Proxy** — запросы через домашние IP.  
Провайдеры: Bright Data, Oxylabs, SmartProxy.  
Стоимость: ~$50–100/мес.

**3. Увеличить интервал** — запускать раз в 24 часа вместо 6 часов.  
WB значительно реже блокирует редкие запросы.

---

### Pinterest API (Trial ограничения)

В Trial-режиме доступны только права на чтение (`pins:read`).  
Для записи (`pins:write`) нужен полный доступ — подать заявку на [developers.pinterest.com](https://developers.pinterest.com).  
Для личного использования обычно одобряют за **1–3 дня**.

---

## Экономика

### Затраты

| Статья | Разово | В месяц |
|--------|--------|---------|
| Разработка MVP | 5 000–15 000 ₽ | — |
| VPS хостинг | — | 300–700 ₽ |
| Residential Proxy (опц.) | — | 3 000–7 000 ₽ |
| ChatGPT API для описаний (опц.) | — | 300–800 ₽ |
| **Итого (минимум)** | **5 000 ₽** | **300–700 ₽** |

Альтернатива без сервера — запуск на ноутбуке или через GitHub Actions (бесплатно до 2 000 мин/мес).

### Окупаемость

- Средний заказ на WB в категории одежда: 2 000–5 000 ₽
- Маржа бренда: ~30–50%
- **1 дополнительный заказ в месяц = окупает хостинг на год**
- Pinterest даёт долгосрочный трафик: пины живут месяцами, в отличие от постов в соцсетях

### Прогноз трафика

- 1 пин ≈ 50–500 просмотров в первый месяц
- При постинге 5 новинок/день → 150 пинов/месяц
- Ожидаемый трафик: **7 500–75 000 просмотров/месяц**
- CTR Pinterest для fashion: 2–5%
- Ожидаемых переходов на WB: **150–3 750/месяц**

---

## Дорожная карта

### v1.0 — MVP (текущая версия)

- [x] Парсинг новинок WB (два endpoint + fallback)
- [x] Обработка фото (Pillow overlay с ценой)
- [x] Публикация в Pinterest API v5
- [x] Дедупликация через SQLite
- [x] DRY RUN режим
- [x] Retry логика + exponential backoff

### v1.1 — Качество контента

- [ ] Генерация описаний через ChatGPT API
- [ ] Автоматические хэштеги по категории товара
- [ ] Carousel pins (несколько фото одного товара)
- [ ] A/B тест: разные форматы описаний

### v1.2 — Аналитика

- [ ] Pinterest Analytics API: трекинг кликов и сохранений
- [ ] Еженедельный отчёт — какие пины дают трафик
- [ ] Telegram-алерты при падении трафика или ошибках публикации

### v2.0 — Мультиплатформенность

- [ ] VK Clips
- [ ] Instagram (через Meta Business API)
- [ ] Telegram-канал бренда
- [ ] Единый pipeline для всех платформ

### v3.0 — SaaS

- [ ] Веб-интерфейс для настройки без редактирования `.env`
- [ ] Поддержка нескольких брендов из одного инстанса
- [ ] Монетизация: подписка для других WB-брендов

---

## Технологии

- **Python 3.12**
- **requests** — HTTP-запросы к WB и Pinterest API
- **Pillow** — обработка изображений, overlay с ценой
- **schedule** — планировщик циклов
- **python-dotenv** — загрузка переменных окружения
- **Pinterest API v5** — публикация пинов
- **SQLite** — хранение истории публикаций

---

## Лицензия

MIT
