# WB → Pinterest Autoposting Bot

Автоматически постит новинки бренда с Wildberries в Pinterest.  
Каждые N часов бот находит новые товары, добавляет оверлей с ценой и публикует пины со ссылкой на карточку WB.

---

## Как это работает

1. Бот запрашивает публичный каталог WB по названию бренда
2. Фильтрует уже опубликованные артикулы (SQLite)
3. Скачивает фото товара и добавляет белую полоску с ценой (Pillow)
4. Публикует пин через Pinterest API v5
5. Повторяет цикл по расписанию (по умолчанию каждые 6 часов)

---

## Получение Pinterest Access Token

### Шаг 1 — Создать приложение

1. Перейдите на [developers.pinterest.com](https://developers.pinterest.com)
2. Войдите в свой Pinterest аккаунт
3. Нажмите **My apps** → **Create app**
4. Заполните название, описание, выберите категорию
5. В разделе **Permissions** включите:
   - `boards:read`
   - `pins:read`
   - `pins:write`
6. Сохраните `App ID` и `App secret key`

### Шаг 2 — Получить токен

**Вариант A: через OAuth 2.0 (рекомендуется для продакшена)**

```
https://www.pinterest.com/oauth/?client_id=YOUR_APP_ID
  &redirect_uri=https://localhost
  &response_type=code
  &scope=boards:read,pins:read,pins:write
  &state=random_string
```

Перейдите по этому URL в браузере → авторизуйтесь → скопируйте `code` из redirect URL.

Обменяйте code на токен:

```bash
curl -X POST https://api.pinterest.com/v5/oauth/token \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -u "YOUR_APP_ID:YOUR_APP_SECRET" \
  -d "grant_type=authorization_code&code=YOUR_CODE&redirect_uri=https://localhost"
```

Из ответа скопируйте `access_token`.

**Вариант B: через UI (для тестирования)**

1. В консоли разработчика перейдите в приложение → **Generate access token**
2. Выберите нужные scopes
3. Скопируйте токен

> Токен действителен **365 дней** — не забудьте обновить его в срок.

---

## Как найти BOARD_ID

**Способ 1 — через API:**

```bash
curl -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  https://api.pinterest.com/v5/boards
```

В ответе найдите нужную доску — её `id` и есть `BOARD_ID`.

**Способ 2 — из URL доски:**

Откройте доску в браузере. URL будет вида:
```
https://www.pinterest.com/username/board-name/
```
Используйте API выше — Pinterest не показывает числовой ID в URL напрямую.

---

## Установка и запуск

### Требования

- Python 3.11+
- pip

### Установка

```bash
# Клонировать репозиторий
git clone https://github.com/yourname/wb-pinterest-bot.git
cd wb-pinterest-bot

# Создать виртуальное окружение
python -m venv venv
source venv/bin/activate      # Linux/Mac
venv\Scripts\activate         # Windows

# Установить зависимости
pip install -r requirements.txt

# Настроить переменные окружения
cp .env.example .env
# Отредактировать .env своими значениями
```

### Запуск

```bash
python main.py
```

Бот запустит первый цикл немедленно, затем будет повторять каждые `CHECK_INTERVAL_HOURS` часов.

### Запуск в фоне (Linux/Mac)

```bash
nohup python main.py > logs/nohup.out 2>&1 &
```

### Запуск через systemd (Linux)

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

## Тестовый запуск (без Pinterest токена)

Режим `DRY_RUN` позволяет проверить работу бота — парсинг WB и обработку изображений — без реального Pinterest-аккаунта. HTTP-запросы к Pinterest API не выполняются.

1. Скопировать `.env.example` в `.env`:
   ```bash
   cp .env.example .env
   ```
2. Установить в `.env` переменную `DRY_RUN=true`
3. Установить `BRAND_NAME=Zarina` (или любой бренд, представленный на WB)
4. Запустить бота:
   ```bash
   python main.py
   ```

В логах вы увидите:
- предупреждение `⚠️  DRY RUN MODE: пины не публикуются, только логирование`
- найденные товары бренда с WB
- для каждого пина — полный JSON-payload, который был бы отправлен в Pinterest API (поле `DRY RUN — пин НЕ отправлен`)

Значения `PINTEREST_ACCESS_TOKEN` и `PINTEREST_BOARD_ID` в `.env` можно оставить как есть из `.env.example` — в режиме DRY_RUN они не используются.

---

## Переменные окружения

| Переменная | Описание | Пример |
|---|---|---|
| `PINTEREST_ACCESS_TOKEN` | Bearer токен Pinterest API v5 | `pina_...` |
| `PINTEREST_BOARD_ID` | ID доски для публикации | `123456789012345678` |
| `BRAND_NAME` | Название бренда на WB | `Zarina` |
| `POST_LIMIT` | Максимум пинов за один цикл | `5` |
| `CHECK_INTERVAL_HOURS` | Интервал проверки в часах | `6` |
| `DATABASE_PATH` | Путь к SQLite базе | `posted_items.db` |

---

## Структура проекта

```
wb_pinterest_bot/
├── .env.example         # шаблон переменных окружения
├── requirements.txt     # зависимости Python
├── README.md
├── main.py              # точка входа, планировщик
├── config.py            # загрузка и валидация .env
├── wb_parser.py         # парсинг новинок WB
├── image_processor.py   # скачивание фото + overlay с ценой
├── pinterest_poster.py  # публикация пина через Pinterest API v5
├── database.py          # SQLite: учёт опубликованных артикулов
├── logger.py            # настройка логирования
└── logs/                # лог-файлы (создаётся автоматически)
    └── bot.log
```

---

## Экономика

### Стоимость запуска

| Статья | Сумма |
|---|---|
| VPS (минимальный, для 24/7) | ~$3–5/мес |
| Pinterest API | Бесплатно |
| WB публичный API | Бесплатно |
| **Итого** | **~$3–5/мес** |

Альтернатива без сервера — запуск на ноутбуке или через GitHub Actions (бесплатно до 2000 мин/мес).

### Потенциальный эффект

- Pinterest пины индексируются Google и дают органический трафик 3–6 месяцев
- Каждый пин — дополнительная точка входа на карточку WB
- При 5 пинах/день × 30 дней = 150 пинов/мес
- Средний пин приносит 50–200 показов/мес в долгосроке
- **7 500 – 30 000 доп. показов товаров в месяц без рекламного бюджета**

---

## Дорожная карта

- [x] MVP: парсинг WB + overlay + постинг пина
- [x] SQLite дедупликация
- [x] Расписание и лимиты
- [ ] Ротация access token (авто-обновление через refresh token)
- [ ] Telegram-уведомления о каждом опубликованном пине
- [ ] Поддержка нескольких брендов из одного инстанса
- [ ] Выбор доски по категории товара
- [ ] Публикация видео-пинов (Reels)
- [ ] Аналитика: клики, сохранения через Pinterest Analytics API
- [ ] Docker-образ для простого деплоя
- [ ] Веб-интерфейс для управления без редактирования .env

---

## Лицензия

MIT
