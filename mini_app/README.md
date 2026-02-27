# Mini App — просмотр Telegram сообщений

Небольшое Flask‑приложение для просмотра содержимого базы `telegram_messages.db`, которую заполняет ваш Telethon/бот.

## Функциональность

- **Главная страница `/` (дашборд)**:
  - количество всех сообщений;
  - количество проанализированных сообщений (`is_summarized = 1`);
  - время последней «выжимки» (MAX(`date`) среди `is_summarized = 1`).
- **Страница `/messages`**:
  - таблица всех сообщений (дата/время, отправитель, chat_id, текст, статус анализа);
  - поиск по `sender` и `text`;
  - пагинация (`page`, `per_page`).

## Структура

- `app.py` — точка входа Flask‑приложения (Mini App).
- `templates/` — HTML‑шаблоны (`base.html`, `index.html`, `messages.html`, `error.html`).
- `static/styles.css` — стили (адаптивный UI, тёмная/светлая тема).

Приложение **не зависит от основного Flask‑сайта** в `flask_app` и может запускаться отдельно.

## Подключение базы данных

Путь к БД задаётся в `app.py`:

```python
DB_PATH = os.path.abspath(os.path.join(BASE_DIR, os.pardir, "telegram_messages.db"))
```

Ожидается файл `telegram_messages.db` в корне репозитория (`d:\Zerocoder_Intensive\telegram_messages.db`).
Если БД нет — будет показана страница с ошибкой и подсказкой.

## Установка и запуск (Windows / PowerShell)

Из корня репозитория:

```powershell
cd mini_app
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install flask
python app.py
```

После запуска Mini App доступен по адресу `http://127.0.0.1:5050/`.

