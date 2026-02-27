## Flask UI для просмотра сообщений

Этот мини‑проект показывает данные из `../telegram_messages.db` (SQLite), которую наполняет ваш Telethon‑скрипт.

### Страницы

- `/` — дашборд:
  - сколько всего сообщений
  - сколько проанализировано (is_summarized = 1)
  - когда была последняя “выжимка” (максимальная `date` среди проанализированных)
- `/messages` — список всех сообщений с датой/временем получения

### Запуск (Windows / PowerShell)

Из корня репозитория:

```powershell
cd flask_app
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd web
python app.py
```

Откройте `http://127.0.0.1:5000/`.

### Примечания

- Приложение читает БД по пути `../telegram_messages.db`. Если вы переименуете/перенесёте БД — поменяйте `DB_PATH` в `flask_app/web/app.py`.
- Поле `date` в вашей БД хранится как строка вида `YYYY-MM-DD HH:MM:SS`, поэтому сортировка по нему работает корректно как по тексту.
