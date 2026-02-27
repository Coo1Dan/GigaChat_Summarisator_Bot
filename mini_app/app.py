from __future__ import annotations

import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

from flask import Flask, render_template, request


BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# mini_app -> корень репозитория
DB_PATH = os.path.abspath(os.path.join(BASE_DIR, os.pardir, "telegram_messages.db"))

app = Flask(__name__, static_folder="static", template_folder="templates")
app.config["DB_PATH"] = DB_PATH


def get_db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


def ensure_db_exists() -> None:
    if not os.path.exists(DB_PATH):
        raise FileNotFoundError(
            f"Не найден файл базы данных: {DB_PATH}. "
            f"Сначала запустите Telethon-скрипт, чтобы создать telegram_messages.db."
        )


def query_one(sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Row:
    with get_db() as con:
        cur = con.execute(sql, params)
        row = cur.fetchone()
        if row is None:
            raise RuntimeError("Ожидалась одна строка результата, но вернулся пустой результат.")
        return row


def query_all(sql: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
    with get_db() as con:
        cur = con.execute(sql, params)
        return list(cur.fetchall())


def parse_db_datetime(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    # В вашей БД: 'YYYY-MM-DD HH:MM:SS'
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


@dataclass(frozen=True)
class DashboardStats:
    total_messages: int
    analyzed_messages: int
    last_summary_at: Optional[datetime]


@app.errorhandler(FileNotFoundError)
def handle_missing_db(err: FileNotFoundError):
    return (
        render_template("error.html", title="База данных не найдена", message=str(err)),
        500,
    )


@app.errorhandler(sqlite3.OperationalError)
def handle_sqlite_operational(err: sqlite3.OperationalError):
    return (
        render_template("error.html", title="Ошибка базы данных", message=str(err)),
        500,
    )


@app.get("/")
def index():
    """
    Главная страница Mini App (дашборд).
    Полностью повторяет логику оригинального Flask-приложения.
    """
    ensure_db_exists()

    total = query_one("SELECT COUNT(*) AS c FROM messages")["c"]
    analyzed = query_one("SELECT COUNT(*) AS c FROM messages WHERE is_summarized = 1")["c"]
    last_summary = query_one(
        "SELECT MAX(date) AS last_date FROM messages WHERE is_summarized = 1"
    )["last_date"]

    stats = DashboardStats(
        total_messages=int(total or 0),
        analyzed_messages=int(analyzed or 0),
        last_summary_at=parse_db_datetime(last_summary),
    )

    return render_template("index.html", stats=stats)


@app.get("/messages")
def messages():
    """
    Страница списка сообщений с пагинацией и поиском.
    """
    ensure_db_exists()

    q = (request.args.get("q") or "").strip()
    page = max(int(request.args.get("page") or 1), 1)
    per_page = min(max(int(request.args.get("per_page") or 50), 10), 200)
    offset = (page - 1) * per_page

    where = ""
    params: list[Any] = []
    if q:
        where = "WHERE (text LIKE ? OR sender LIKE ?)"
        like = f"%{q}%"
        params.extend([like, like])

    total_row = query_one(f"SELECT COUNT(*) AS c FROM messages {where}", tuple(params))
    total_count = int(total_row["c"] or 0)

    rows = query_all(
        f"""
        SELECT id, chat_id, sender, text, date, is_summarized, summary
        FROM messages
        {where}
        ORDER BY date DESC, id DESC
        LIMIT ? OFFSET ?
        """,
        tuple(params + [per_page, offset]),
    )

    total_pages = max((total_count + per_page - 1) // per_page, 1)
    page = min(page, total_pages)

    return render_template(
        "messages.html",
        rows=rows,
        q=q,
        page=page,
        per_page=per_page,
        total_count=total_count,
        total_pages=total_pages,
    )


if __name__ == "__main__":
    # Отдельный запуск Mini App, не зависящий от основного Flask-сайта.
    app.run(host="127.0.0.1", port=5050, debug=True)

