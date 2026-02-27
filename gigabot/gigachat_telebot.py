import base64
import logging
import os
import sqlite3
from typing import Optional, List

import requests
import telebot
from dotenv import load_dotenv


load_dotenv()

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("gigachat_telebot")

telebot.logger.setLevel(logging.INFO)

# ---- Конфигурация из окружения ----

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CLIENT_ID = os.getenv("CLIENT_ID")
CLIENT_SECRET = os.getenv("CLIENT_SECRET")
# Необязательный путь к корневому сертификату Сбера
SBER_CERT_PATH = os.getenv("SBER_CERT_PATH")
BOT_CHAT_ID_ENV = os.getenv("BOT_CHAT_ID")  # chat_id диалога с ботом из БД telethon
BOT_CHAT_ID: Optional[int]
try:
    BOT_CHAT_ID = int(BOT_CHAT_ID_ENV) if BOT_CHAT_ID_ENV else None
except ValueError:
    BOT_CHAT_ID = None

if not TELEGRAM_BOT_TOKEN:
    raise RuntimeError("Переменная окружения TELEGRAM_BOT_TOKEN не задана")

if not CLIENT_ID or not CLIENT_SECRET:
    raise RuntimeError("Переменные окружения CLIENT_ID / CLIENT_SECRET не заданы")


# ---- Пути к базам данных ----

# БД та же, что у Telethon: в корне проекта (родитель каталога gigabot)
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
TELEGRAM_DB_PATH = os.path.join(PROJECT_ROOT, "telegram_messages.db")


# ---- Функции для работы с GigaChat ----

GIGACHAT_OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
GIGACHAT_CHAT_URL = "https://gigachat.devices.sberbank.ru/api/v1/chat/completions"
GIGACHAT_MODELS_URL = "https://gigachat.devices.sberbank.ru/api/v1/models"


def _build_basic_auth_header(client_id: str, client_secret: str) -> str:
    """
    Строит значение заголовка Authorization в формате Basic base64(id:secret).
    """
    raw = f"{client_id}:{client_secret}".encode("utf-8")
    b64 = base64.b64encode(raw).decode("ascii")
    return f"Basic {b64}"


def _get_verify_param():
    """
    Возвращает значение для параметра verify в requests.

    - Если задан SBER_CERT_PATH, то используем его (путь к корневому сертификату Сбера).
    - Иначе используем True — стандартная проверка сертификата из системного хранилища.
    """
    return SBER_CERT_PATH or True


def get_gigachat_access_token(scope: str = "GIGACHAT_API_PERS") -> Optional[str]:
    """
    Получение OAuth-токена GigaChat.
    """
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json",
        "RqUID": CLIENT_ID,  # передаём CLIENT_ID из .env
        "Authorization": _build_basic_auth_header(CLIENT_ID, CLIENT_SECRET),
    }
    data = {"scope": scope}

    try:
        resp = requests.post(
            GIGACHAT_OAUTH_URL,
            headers=headers,
            data=data,
            timeout=15,
            verify=_get_verify_param(),
        )
    except requests.RequestException as e:
        logger.error("Ошибка при запросе токена GigaChat: %s", e)
        return None

    if not resp.ok:
        logger.error("Не удалось получить токен GigaChat: %s - %s", resp.status_code, resp.text)
        return None

    try:
        data = resp.json()
    except ValueError:
        logger.error("Некорректный JSON при получении токена: %s", resp.text)
        return None

    access_token = data.get("access_token")
    if not access_token:
        logger.error("Ответ не содержит access_token: %s", data)
        return None

    return access_token


def ask_gigachat(question: str) -> str:
    """
    Отправляет запрос в GigaChat и возвращает ответ модели.
    """
    access_token = get_gigachat_access_token()
    if not access_token:
        return "😔 Не удалось получить токен GigaChat. Попробуйте позже."

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    payload = {
        "model": "GigaChat",
        "messages": [
            {"role": "system", "content": "Ты полезный ассистент."},
            {"role": "user", "content": question},
        ],
        "temperature": 0.7,
        "top_p": 0.9,
        "max_tokens": 512,
    }

    try:
        resp = requests.post(
            GIGACHAT_CHAT_URL,
            headers=headers,
            json=payload,
            timeout=30,
            verify=_get_verify_param(),
        )
    except requests.RequestException as e:
        logger.error("Ошибка при запросе в GigaChat: %s", e)
        return "Ошибка при обращении к GigaChat. Попробуйте ещё раз."

    if not resp.ok:
        logger.error("GigaChat вернул ошибку: %s - %s", resp.status_code, resp.text)
        return "GigaChat вернул ошибку. Попробуйте позже."

    try:
        data = resp.json()
    except ValueError:
        logger.error("Некорректный JSON от GigaChat: %s", resp.text)
        return "Не удалось разобрать ответ от GigaChat."

    # Структура максимально похожа на OpenAI Chat Completions
    try:
        return data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        logger.error("Неожиданная структура ответа GigaChat: %s", data)
        return "Ответ от GigaChat в неожиданном формате."


def get_gigachat_models() -> str:
    """
    Возвращает список доступных моделей GigaChat в виде текста.
    """
    access_token = get_gigachat_access_token()
    if not access_token:
        return "Не удалось получить токен GigaChat. Попробуйте позже."

    headers = {
        "Accept": "application/json",
        "Authorization": f"Bearer {access_token}",
    }

    try:
        resp = requests.get(
            GIGACHAT_MODELS_URL,
            headers=headers,
            timeout=15,
            verify=_get_verify_param(),
        )
    except requests.RequestException as e:
        logger.error("Ошибка при запросе списка моделей GigaChat: %s", e)
        return "Ошибка при получении списка моделей GigaChat."

    if not resp.ok:
        logger.error(
            "GigaChat вернул ошибку при запросе моделей: %s - %s",
            resp.status_code,
            resp.text,
        )
        return "GigaChat вернул ошибку при получении списка моделей."

    try:
        data = resp.json()
    except ValueError:
        logger.error("Некорректный JSON от GigaChat (models): %s", resp.text)
        return "Не удалось разобрать ответ со списком моделей GigaChat."

    models = data.get("data") or data.get("models")
    if not models:
        return f"Ответ не содержит список моделей: {data}"

    lines = []
    for m in models:
        mid = m.get("id") or m.get("name") or "unknown"
        desc = m.get("description") or ""
        if desc:
            lines.append(f"- {mid}: {desc}")
        else:
            lines.append(f"- {mid}")

    return "Доступные модели GigaChat:\n" + "\n".join(lines)


# ---- Работа с локальной БД сообщений (из telethon) ----

def _fetch_new_messages(limit: int = 200) -> List[tuple]:
    """
    Возвращает список НОВЫХ сообщений из БД.
    Каждое сообщение: (id, chat_id, sender, text, date)

    Новыми считаются сообщения, у которых is_summarized = 0 или NULL.
    Если задан BOT_CHAT_ID, сообщения из этого чата исключаются.
    """
    if not os.path.exists(TELEGRAM_DB_PATH):
        logger.warning("Файл базы данных с сообщениями не найден: %s", TELEGRAM_DB_PATH)
        return []

    conn = sqlite3.connect(TELEGRAM_DB_PATH)
    try:
        cursor = conn.cursor()

        base_query = """
            SELECT id, chat_id, sender, text, date
            FROM messages
            WHERE COALESCE(is_summarized, 0) = 0
        """
        params: List[object] = []

        if BOT_CHAT_ID is not None:
            base_query += " AND chat_id <> ?"
            params.append(BOT_CHAT_ID)

        base_query += " ORDER BY id ASC LIMIT ?"
        params.append(limit)

        cursor.execute(base_query, params)
        rows = cursor.fetchall()
        return rows
    finally:
        conn.close()


def get_unprocessed_messages_count() -> int:
    """
    Возвращает количество необработанных (не суммаризированных) сообщений в БД.

    Необработанные = COALESCE(is_summarized, 0) = 0.
    Если задан BOT_CHAT_ID, исключаем сообщения чата с ботом.
    """
    if not os.path.exists(TELEGRAM_DB_PATH):
        return 0

    conn = sqlite3.connect(TELEGRAM_DB_PATH)
    try:
        cursor = conn.cursor()
        sql = "SELECT COUNT(*) FROM messages WHERE COALESCE(is_summarized, 0) = 0"
        params: List[object] = []
        if BOT_CHAT_ID is not None:
            sql += " AND chat_id <> ?"
            params.append(BOT_CHAT_ID)
        cursor.execute(sql, params)
        row = cursor.fetchone()
        return int(row[0] or 0) if row else 0
    finally:
        conn.close()


def get_latest_summary() -> Optional[str]:
    """
    Возвращает последнюю созданную выжимку (по date DESC, id DESC) или None, если её нет.

    Берём только строки, где summary не NULL/не пустой и is_summarized = 1.
    Если задан BOT_CHAT_ID, исключаем сообщения из чата бота.
    """
    if not os.path.exists(TELEGRAM_DB_PATH):
        return None

    conn = sqlite3.connect(TELEGRAM_DB_PATH)
    try:
        cursor = conn.cursor()
        sql = """
            SELECT sender, summary, date
            FROM messages
            WHERE COALESCE(is_summarized, 0) = 1
              AND summary IS NOT NULL
              AND TRIM(summary) <> ''
        """
        params: List[object] = []
        if BOT_CHAT_ID is not None:
            sql += " AND chat_id <> ?"
            params.append(BOT_CHAT_ID)
        sql += " ORDER BY date DESC, id DESC LIMIT 1"

        cursor.execute(sql, params)
        row = cursor.fetchone()
        if not row:
            return None

        sender, summary, date = row
        sender_display = (sender or "Неизвестный отправитель").strip()
        date_display = (date or "").strip()

        if date_display:
            return f"Последняя выжимка ({date_display})\n\n**{sender_display}**: {summary}"
        return f"Последняя выжимка\n\n**{sender_display}**: {summary}"
    finally:
        conn.close()


def summarize_new_messages() -> str:
    """
    Делает выжимку по НОВЫМ сообщениям из базы, которую наполняет скрипт Telethon.
    Повторный вызов обрабатывает только те сообщения, у которых is_summarized = 0.

    ВАЖНО: в колонке summary для КАЖДОГО сообщения хранится своя выжимка,
    а не общий итог по всем сообщениям сразу.

    Любые сообщения в чате бота (BOT_CHAT_ID) считаются всегда суммаризированными:
    для них is_summarized = 1, summary = NULL, и в GigaChat они НЕ отправляются.
    """
    # Сначала, если известен chat_id чата с ботом из БД Telethon, помечаем все его сообщения
    # как уже суммаризированные, чтобы они никогда не попадали в суммаризацию.
    if BOT_CHAT_ID is not None and os.path.exists(TELEGRAM_DB_PATH):
        try:
            conn_mark = sqlite3.connect(TELEGRAM_DB_PATH)
            cur_mark = conn_mark.cursor()
            cur_mark.execute(
                """
                UPDATE messages
                SET is_summarized = 1, summary = NULL
                WHERE COALESCE(is_summarized, 0) = 0
                  AND chat_id = ?
                """,
                (BOT_CHAT_ID,),
            )
            conn_mark.commit()
        except Exception as e:
            logger.error("Не удалось пометить сообщения бота как суммаризированные: %s", e)
        finally:
            try:
                conn_mark.close()
            except Exception:
                pass

    rows = _fetch_new_messages()
    total_new = len(rows)
    if total_new == 0:
        return "Новых сообщений в базе нет — выжимка не требуется."

    # Для каждого нового сообщения считаем ОТДЕЛЬНУЮ выжимку и сохраняем её в колонку summary
    try:
        conn = sqlite3.connect(TELEGRAM_DB_PATH)
        cursor = conn.cursor()

        result_lines: List[str] = []

        for msg_id, chat_id, sender, text, date in rows:
            original_text = (text or "").strip()

            if not original_text:
                # Пустой текст — помечаем как обработанный без выжимки
                cursor.execute(
                    "UPDATE messages SET is_summarized = 1, summary = NULL WHERE id = ?",
                    (msg_id,),
                )
                continue

            prompt = (
                "Сделай очень краткую выжимку (1‑2 предложения) из следующего сообщения Telegram.\n"
                "Не добавляй вводных фраз, типа 'в этом сообщении говорится...'.\n"
                "Пиши по-русски.\n\n"
                f"Сообщение:\n{original_text}"
            )

            summary = ask_gigachat(prompt)

            # Если GigaChat вернул осмысленный текст — сохраняем его как выжимку
            if summary and not summary.startswith("😔 Не удалось получить токен GigaChat"):
                sender_display = (sender or "Неизвестный отправитель").strip()
                cursor.execute(
                    "UPDATE messages SET is_summarized = 1, summary = ? WHERE id = ?",
                    (summary, msg_id),
                )
                # Имя отправителя делаем визуально заметным через звёздочки (**имя**)
                result_lines.append(f"**{sender_display}**: {summary}")
            else:
                # Помечаем как обработанное, чтобы не зациклиться на ошибочных сообщениях
                cursor.execute(
                    "UPDATE messages SET is_summarized = 1, summary = NULL WHERE id = ?",
                    (msg_id,),
                )

        conn.commit()

    except Exception as e:
        logger.error("Ошибка при сохранении выжимок по сообщениям: %s", e)
        return "Произошла ошибка при сохранении выжимок по сообщениям."
    finally:
        try:
            conn.close()
        except Exception:
            pass

    if not result_lines:
        return (
            f"Новых сообщений без выжимки: {total_new}.\n"
            "Новые сообщения обработаны, но выжимки не были созданы (возможно, все сообщения пустые)."
        )

    return (
        f"Новых сообщений без выжимки: {total_new}.\n\n"
        "Выжимки по новым сообщениям:\n\n" + "\n\n".join(result_lines)
    )


# ---- Telegram-бот на telebot ----

# Используем режим без разметки, чтобы Telegram не "съедал" подчёркивания в командах
bot = telebot.TeleBot(TELEGRAM_BOT_TOKEN, parse_mode=None)


@bot.message_handler(commands=["start", "help"])
def send_welcome(message: telebot.types.Message) -> None:
    text = (
        "Привет! Я бот с интеграцией GigaChat API.\n\n"
        "Доступные команды:\n"
        "/start или /help — показать это сообщение\n"
        "/gigachat <текст> — задать вопрос в GigaChat\n"
        "/gigachat_models — получить список доступных моделей GigaChat\n"
        "/summarize — сделать выжимку по новым сообщениям из базы\n"
        "/status - показать количество необработанных сообщений\n"
        "/latest_summary - показать последнюю созданную выжимку\n\n"
        "Также вы можете просто написать мне сообщение без команды, и я отвечу через GigaChat!"
    )
    bot.reply_to(message, text)


@bot.message_handler(commands=["gigachat_models"])
def handle_gigachat_models(message: telebot.types.Message) -> None:
    """
    Команда /gigachat_models — вывести список доступных моделей.
    """
    chat_id = message.chat.id
    bot.send_chat_action(chat_id, "typing")
    text = get_gigachat_models()
    bot.send_message(chat_id, text)


@bot.message_handler(commands=["summarize"])
def handle_summarize(message: telebot.types.Message) -> None:
    """
    Команда /summarize — сделать выжимку по НОВЫМ сообщениям из базы.
    """
    chat_id = message.chat.id
    bot.send_chat_action(chat_id, "typing")

    summary = summarize_new_messages()

    MAX_LEN = 4000
    for i in range(0, len(summary), MAX_LEN):
        bot.send_message(chat_id, summary[i : i + MAX_LEN])


@bot.message_handler(commands=["status"])
def handle_status(message: telebot.types.Message) -> None:
    """
    Команда /status — показать количество необработанных сообщений.
    """
    chat_id = message.chat.id
    bot.send_chat_action(chat_id, "typing")

    count = get_unprocessed_messages_count()
    bot.send_message(chat_id, f"Необработанных сообщений в базе: {count}")


@bot.message_handler(commands=["latest_summary"])
def handle_latest_summary(message: telebot.types.Message) -> None:
    """
    Команда /latest_summary — показать последнюю созданную выжимку.
    """
    chat_id = message.chat.id
    bot.send_chat_action(chat_id, "typing")

    latest = get_latest_summary()
    if not latest:
        bot.send_message(chat_id, "Пока нет ни одной выжимки (summary). Сначала выполните /summarize.")
        return

    MAX_LEN = 4000
    for i in range(0, len(latest), MAX_LEN):
        bot.send_message(chat_id, latest[i : i + MAX_LEN])


@bot.message_handler(commands=["gigachat"])
def handle_gigachat_command(message: telebot.types.Message) -> None:
    """
    Команда /gigachat <текст> — отправка запроса в GigaChat.
    """
    full_text = message.text or ""
    parts = full_text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].strip():
        bot.reply_to(message, "Использование: `/gigachat <текст вопроса>`")
        return

    question = parts[1].strip()
    chat_id = message.chat.id
    bot.send_chat_action(chat_id, "typing")

    answer = ask_gigachat(question)

    MAX_LEN = 4000
    for i in range(0, len(answer), MAX_LEN):
        bot.send_message(chat_id, answer[i : i + MAX_LEN])


@bot.message_handler(func=lambda m: not (m.text or "").startswith("/"))
def handle_message(message: telebot.types.Message) -> None:
    user_text = message.text or ""
    if not user_text.strip():
        bot.reply_to(message, "Отправь, пожалуйста, текстовое сообщение.")
        return

    chat_id = message.chat.id
    bot.send_chat_action(chat_id, "typing")

    answer = ask_gigachat(user_text)

    # делим длинные ответы, чтобы не упереться в ограничение Telegram
    MAX_LEN = 4000
    for i in range(0, len(answer), MAX_LEN):
        bot.send_message(chat_id, answer[i : i + MAX_LEN])


def main() -> None:
    logger.info("Запускаю Telegram-бота...")
    print(
        "\nБот запущен.\n"
        "Чтобы остановить его:\n"
        "- в этом терминале нажмите Ctrl+C\n"
        "- или нажмите кнопку Стоп/Stop в IDE.\n"
    )
    bot.infinity_polling(skip_pending=True)


if __name__ == "__main__":
    main()