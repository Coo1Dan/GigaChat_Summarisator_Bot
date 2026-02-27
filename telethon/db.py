"""
Модуль для работы с локальной базой данных SQLite.
Обеспечивает сохранение и получение сообщений из Telegram.
"""

import sqlite3
import logging
import os
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)

# Имя файла базы данных (всегда в корневой папке проекта)
# telethon/db.py -> telethon -> корень проекта
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
DB_NAME = os.path.join(PROJECT_ROOT, 'telegram_messages.db')


def init_db():
    """
    Инициализирует базу данных и создает таблицу messages, если она не существует.
    """
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        
        # Проверяем текущую структуру таблицы messages.
        # Если она не совпадает с ожидаемой (id, chat_id, sender, text, date, is_summarized, summary),
        # пересоздаём таблицу с нужной структурой.
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='messages'")
        has_table = cursor.fetchone() is not None

        recreate = False
        if has_table:
            cursor.execute("PRAGMA table_info(messages)")
            cols = [row[1] for row in cursor.fetchall()]  # имена столбцов
            expected = ["id", "chat_id", "sender", "text", "date", "is_summarized", "summary"]
            if cols != expected:
                logger.info(
                    f"Структура таблицы messages ({cols}) не соответствует ожидаемой {expected}. "
                    f"Таблица будет пересоздана."
                )
                recreate = True
        else:
            recreate = True

        if recreate:
            cursor.execute("DROP TABLE IF EXISTS messages")
            cursor.execute(
                '''
                CREATE TABLE messages (
                    id INTEGER PRIMARY KEY,
                    chat_id INTEGER NOT NULL,
                    sender TEXT,
                    text TEXT,
                    date TEXT NOT NULL,
                    is_summarized INTEGER NOT NULL DEFAULT 0,
                    summary TEXT
                )
                '''
            )
        
        conn.commit()
        conn.close()
        logger.info(f"База данных {DB_NAME} инициализирована успешно")
    except Exception as e:
        logger.error(f"Ошибка при инициализации базы данных: {e}")
        raise


def save_message(message_id: int, chat_id: int, sender: Optional[str],
                 text: Optional[str], date: datetime) -> bool:
    """
    Сохраняет сообщение в базу данных.
    
    Args:
        message_id: ID сообщения в Telegram
        chat_id: ID чата
        sender: Имя отправителя (может быть None)
        text: Текст сообщения (может быть None)
        date: Дата и время сообщения
        
    Returns:
        True если сообщение сохранено, False если уже существует
    """
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        
        # Нормализация данных перед сохранением
        if sender in ("@None", "None"):
            sender = None
        if text is None:
            # В базе не хотим NULL для текста
            text = ""

        # Проверка на дубликаты перед вставкой
        cursor.execute('SELECT id FROM messages WHERE id = ?', (message_id,))
        if cursor.fetchone():
            logger.debug(f"Сообщение с ID {message_id} уже существует в базе")
            conn.close()
            return False
        
        # Конвертация UTC времени в локальное время
        # Telethon возвращает datetime в UTC, конвертируем в локальное время
        if date.tzinfo is None:
            # Если timezone не указан, считаем что это UTC
            date = date.replace(tzinfo=timezone.utc)
        
        # Конвертация в локальное время системы
        local_date = date.astimezone()
        
        # Преобразование datetime в строку для хранения (без timezone info)
        date_str = local_date.strftime('%Y-%m-%d %H:%M:%S')
        
        # Вставка нового сообщения
        cursor.execute('''
            INSERT INTO messages (id, chat_id, sender, text, date, is_summarized, summary)
            VALUES (?, ?, ?, ?, ?, 0, NULL)
        ''', (message_id, chat_id, sender, text, date_str))
        
        conn.commit()
        conn.close()
        logger.debug(f"Сообщение {message_id} сохранено в базу данных")
        return True
        
    except sqlite3.IntegrityError:
        # Сообщение уже существует (UNIQUE constraint)
        logger.debug(f"Сообщение с ID {message_id} уже существует (IntegrityError)")
        return False
    except Exception as e:
        logger.error(f"Ошибка при сохранении сообщения {message_id}: {e}")
        return False


def get_message_count() -> int:
    """
    Возвращает общее количество сообщений в базе данных.
    
    Returns:
        Количество сообщений
    """
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute('SELECT COUNT(*) FROM messages')
        count = cursor.fetchone()[0]
        conn.close()
        return count
    except Exception as e:
        logger.error(f"Ошибка при получении количества сообщений: {e}")
        return 0


def clear_database() -> bool:
    """
    Очищает все сообщения из базы данных, оставляя структуру таблицы.
    
    Returns:
        True если очистка прошла успешно, False в случае ошибки
    """
    try:
        conn = sqlite3.connect(DB_NAME)
        cursor = conn.cursor()
        cursor.execute('DELETE FROM messages')
        deleted_count = cursor.rowcount
        conn.commit()
        conn.close()
        logger.info(f"База данных очищена. Удалено {deleted_count} сообщений")
        return True
    except Exception as e:
        logger.error(f"Ошибка при очистке базы данных: {e}")
        return False


def delete_database() -> bool:
    """
    Полностью удаляет файл базы данных.
    
    Returns:
        True если файл удален успешно, False в случае ошибки
    """
    try:
        if os.path.exists(DB_NAME):
            os.remove(DB_NAME)
            logger.info(f"Файл базы данных {DB_NAME} удален")
            return True
        else:
            logger.warning(f"Файл базы данных {DB_NAME} не найден")
            return False
    except Exception as e:
        logger.error(f"Ошибка при удалении файла базы данных: {e}")
        return False
