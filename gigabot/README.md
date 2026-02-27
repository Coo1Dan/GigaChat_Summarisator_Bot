# gigabot — Telegram бот + GigaChat + суммаризация сообщений

Этот модуль описывает проект в файле `gigachat_telebot.py` — Telegram‑бот на `pyTelegramBotAPI` (`telebot`), который:

- отвечает на сообщения пользователей через **GigaChat API**
- по команде делает **выжимку новых сообщений** из локальной SQLite БД `telegram_messages.db` (эту БД наполняет ваш Telethon‑скрипт)
- сохраняет результат в БД (помечает сообщения обработанными и кладёт краткую выжимку в поле `summary`)

## Команды бота

- `/start` или `/help` — показать справку
- `/gigachat <текст>` — задать вопрос в GigaChat
- `/gigachat_models` — получить список доступных моделей GigaChat
- `/summarize` — сделать выжимку по новым сообщениям из базы
- `/status` — показать количество необработанных сообщений
- `/latest_summary` — показать последнюю созданную выжимку

## Ключевая логика (высокоуровнево)

1. При старте загружаются переменные окружения через `dotenv`.
2. Для запросов в GigaChat:
   - берётся `CLIENT_ID`/`CLIENT_SECRET`
   - запрашивается OAuth токен в `GIGACHAT_OAUTH_URL`
   - далее выполняются запросы `chat/completions` (ответ ассистента) и `models` (список моделей)
3. Для суммаризации сообщений:
   - из `telegram_messages.db` выбираются только **новые** сообщения: `COALESCE(is_summarized, 0) = 0`
   - (опционально) исключаются сообщения из чата бота, если задан `BOT_CHAT_ID`
   - по каждому сообщению формируется промпт “сделай краткую выжимку 1–2 предложения”
   - результат записывается в БД: `is_summarized = 1`, `summary = <текст>`

## Переменные окружения (.env)

Минимально необходимые:

- **`TELEGRAM_BOT_TOKEN`** — токен Telegram‑бота
- **`CLIENT_ID`** — клиентский id для GigaChat OAuth (используется также как `RqUID`)
- **`CLIENT_SECRET`** — секрет для GigaChat OAuth

Опционально:

- **`SBER_CERT_PATH`** — путь к корневому сертификату Сбера (если нужно явно прокинуть `verify` в `requests`)
- **`BOT_CHAT_ID`** — `chat_id` диалога с ботом (чтобы сообщения бота/из диалога с ботом не попадали в суммаризацию)

## База данных

- **Файл**: `telegram_messages.db` в корне проекта
- **Таблица**: `messages`
- **Используемые поля**:
  - `id`, `chat_id`, `sender`, `text`, `date`
  - `is_summarized` — 0/1 (или NULL). Новые сообщения — где `COALESCE(is_summarized, 0) = 0`
  - `summary` — краткая выжимка для **каждого** сообщения (не общий итог по всей пачке)

Важно: если задан `BOT_CHAT_ID`, бот сначала помечает *все новые* сообщения с этим `chat_id` как обработанные (`is_summarized=1`, `summary=NULL`), чтобы они **никогда** не ушли в GigaChat и не создавали “самосуммаризацию” диалога с ботом.

## Функции и их назначение

### Интеграция с GigaChat

- **`_build_basic_auth_header(client_id, client_secret)`**
  - собирает Basic Auth заголовок `Authorization: Basic base64(id:secret)`

- **`_get_verify_param()`**
  - возвращает `SBER_CERT_PATH` или `True` для TLS‑проверки в `requests`

- **`get_gigachat_access_token(scope="GIGACHAT_API_PERS")`**
  - получает OAuth токен
  - возвращает строку токена или `None` при ошибке

- **`ask_gigachat(question)`**
  - вызывает endpoint chat completions
  - возвращает текст ответа модели (или текст ошибки “человеческим” сообщением)

- **`get_gigachat_models()`**
  - запрашивает список доступных моделей и форматирует его как текст

### Работа с БД сообщений

- **`_fetch_new_messages(limit=200)`**
  - выбирает новые сообщения (`is_summarized=0/NULL`), сортирует по `id ASC`, ограничивает `LIMIT`
  - при заданном `BOT_CHAT_ID` исключает чат бота (`chat_id <> BOT_CHAT_ID`)

- **`get_unprocessed_messages_count()`**
  - возвращает количество необработанных сообщений (`COALESCE(is_summarized, 0) = 0`)
  - при заданном `BOT_CHAT_ID` исключает чат бота

- **`get_latest_summary()`**
  - возвращает последнюю созданную выжимку (по `date DESC, id DESC`)
  - берёт только строки с `summary IS NOT NULL` и непустым `summary`

- **`summarize_new_messages()`**
  - основной пайплайн суммаризации:
    - берёт новые сообщения
    - для каждого формирует промпт и вызывает `ask_gigachat`
    - пишет `summary` и помечает строку `is_summarized=1`
  - возвращает текст отчёта для отправки в Telegram

### Telegram‑хендлеры (команды бота)

- **`/start`, `/help`** → `send_welcome()`
  - справка по командам

- **`/gigachat_models`** → `handle_gigachat_models()`
  - выводит список моделей

- **`/summarize`** → `handle_summarize()`
  - запускает суммаризацию новых сообщений из БД и шлёт результат частями (по 4000 символов)

- **`/status`** → `handle_status()`
  - показывает количество необработанных сообщений в БД

- **`/latest_summary`** → `handle_latest_summary()`
  - показывает последнюю созданную выжимку (если она есть)

- **`/gigachat <вопрос>`** → `handle_gigachat_command()`
  - задаёт вопрос GigaChat и отправляет ответ частями (по 4000 символов)

- **Любой текст без команды** → `handle_message()`
  - пересылает текст в GigaChat и отвечает пользователю

### Точка входа

- **`main()`**
  - запускает `bot.infinity_polling(skip_pending=True)`

## Запуск (Windows / PowerShell)

Из корня проекта:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python .\gigachat_telebot.py
```

Перед запуском убедитесь, что заполнен `.env`.

## Типичные проблемы

- **`telegram_messages.db` не существует**
  - сначала запустите Telethon‑скрипт, который создаёт и наполняет БД

- **TLS/сертификаты при запросе GigaChat**
  - попробуйте указать `SBER_CERT_PATH` на корневой сертификат (например, `certs/sber_root_ca.pem`)

- **Суммаризация “не находит” новые сообщения**
  - проверьте, что `is_summarized` действительно 0/NULL у нужных строк
  - проверьте `BOT_CHAT_ID`: если он задан неверно, можно случайно исключить нужный чат

