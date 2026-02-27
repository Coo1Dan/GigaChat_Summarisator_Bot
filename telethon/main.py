"""
Telegram-скрипт для работы с сообщениями через библиотеку Telethon.
Получает сообщения из чатов, сохраняет их в локальную базу данных SQLite
и отслеживает новые сообщения в реальном времени.
"""

import asyncio
import logging
import sys
from telethon import TelegramClient, events
from telethon.errors import SessionPasswordNeededError, FloodWaitError
from config import API_ID, API_HASH, SESSION_NAME
from db import init_db, save_message

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('telegram_client.log', encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)

logger = logging.getLogger(__name__)


def get_display_name(entity):
    """
    Возвращает компактное имя пользователя/канала/чата для логов и БД.
    Никогда не возвращает полное строковое представление объекта Telethon.
    """
    if entity is None:
        return None

    try:
        # Для каналов/чатов сначала используем title
        title = getattr(entity, "title", None)
        if title:
            return title

        first_name = getattr(entity, "first_name", None)
        last_name = getattr(entity, "last_name", None)
        username = getattr(entity, "username", None)

        if first_name or last_name:
            full_name = (first_name or "").strip()
            if last_name:
                full_name = f"{full_name} {last_name}".strip()
            if full_name:
                return full_name

        if username:
            return f"@{username}"

        entity_id = getattr(entity, "id", None)
        if entity_id is not None:
            return f"id={entity_id}"

        return None
    except Exception:
        return None

# Отключаем "шум" от внутренних логов Telethon ниже WARNING
logging.getLogger("telethon").setLevel(logging.WARNING)

# Создание клиента Telegram
client = TelegramClient(SESSION_NAME, API_ID, API_HASH)


async def get_dialogs():
    """
    Получает список всех доступных диалогов (чатов).
    """
    try:
        logger.info("Получение списка диалогов...")
        dialogs = await client.get_dialogs(limit=10)
        
        print("\nДоступные чаты:")
        for i, dialog in enumerate(dialogs, 1):
            print(f"{i}. {dialog.name} (ID: {dialog.id})")
        
        return dialogs
    except Exception as e:
        logger.error(f"Ошибка при получении диалогов: {e}")
        raise


async def get_chat_messages(chat_id, limit=100):
    """
    Собирает последние N сообщений из указанного чата и сохраняет их в базу данных.
    
    Args:
        chat_id: ID чата или username
        limit: Количество сообщений для получения
    """
    try:
        logger.info(f"Сбор сообщений из чата: {chat_id}")
        
        # Получение информации о чате
        entity = await client.get_entity(chat_id)
        chat_title = get_display_name(entity) or str(chat_id)
        logger.info(f"Название чата: {chat_title}")
        
        # Получение сообщений:
        # Набираем именно `limit` текстовых сообщений, пропуская медиа без текста.
        saved_count = 0
        # Идём от самых новых сообщений к более старым, пока не наберём нужное
        async for message in client.iter_messages(entity):
            if saved_count >= limit:
                break

            # Извлечение данных сообщения
            sender = get_display_name(message.sender) if message.sender else None
            # Гарантируем, что sender не будет '@None'
            if sender in ("@None", "None"):
                sender = None
            
            # Оставляем в БД только текстовые сообщения.
            # Медиа-сообщения (без текстовой части) пропускаем полностью.
            if not message.message:
                continue
            text = message.message
            
            # Получение chat_id
            chat_id = None
            if hasattr(message, 'chat_id'):
                chat_id = message.chat_id
            elif hasattr(message, 'peer_id'):
                if hasattr(message.peer_id, 'channel_id'):
                    chat_id = message.peer_id.channel_id
                elif hasattr(message.peer_id, 'chat_id'):
                    chat_id = message.peer_id.chat_id
                elif hasattr(message.peer_id, 'user_id'):
                    chat_id = message.peer_id.user_id
            
            if chat_id is None:
                chat_id = entity.id
            
            # Сохранение сообщения в базу данных
            if save_message(message.id, chat_id, sender, text, message.date):
                saved_count += 1
        
        logger.info(f"Сохранено {saved_count} новых сообщений из чата {chat_id}")
        print(f"Сохранено {saved_count} новых сообщений из чата {chat_id}")
        
    except Exception as e:
        logger.error(f"Ошибка при получении сообщений из чата {chat_id}: {e}")
        raise


@client.on(events.NewMessage)
async def handle_new_message(event):
    """
    Асинхронный обработчик новых сообщений в реальном времени.
    Автоматически вызывается при получении нового сообщения.
    """
    try:
        # Получение информации о чате
        chat = await event.get_chat()
        chat_title = get_display_name(chat) or "[неизвестный чат]"
        
        # Извлечение данных сообщения
        sender = None
        sender_obj = await event.get_sender()
        if sender_obj:
            sender = get_display_name(sender_obj)
        # Гарантируем, что sender не будет '@None'
        if sender in ("@None", "None"):
            sender = None
        
        # Текст сообщения:
        # - для текстовых сообщений сохраняем текст;
        # - медиа-сообщения (без текста) в БД не сохраняем.
        is_media_only = not bool(event.message.message)
        if is_media_only:
            text = "[медиа]"
        else:
            text = event.message.message
        
        # Получение chat_id — логика такая же, как в get_chat_messages,
        # чтобы поведение было единообразным.
        chat_id = None
        msg = event.message
        if hasattr(msg, "chat_id"):
            chat_id = msg.chat_id
        elif hasattr(msg, "peer_id"):
            peer = msg.peer_id
            if hasattr(peer, "channel_id"):
                chat_id = peer.channel_id
            elif hasattr(peer, "chat_id"):
                chat_id = peer.chat_id
            elif hasattr(peer, "user_id"):
                chat_id = peer.user_id

        if chat_id is None:
            chat_id = getattr(chat, "id", None)
        
        # Вывод в консоль
        message_preview = text[:50] + "..." if text and len(text) > 50 else text or "[медиа]"
        print(f"[{chat_title}] {sender}: {message_preview}")
        
        # Сохранение сообщения в базу данных — только для текстовых сообщений.
        # Медиа без текста не сохраняем и не логируем как предупреждение.
        if is_media_only:
            return

        if chat_id is not None:
            saved = save_message(msg.id, chat_id, sender, text, msg.date)
            if saved:
                logger.debug(
                    f"Новое сообщение сохранено: {msg.id} (chat_id={chat_id}) из чата {chat_title}"
                )
            else:
                logger.debug(
                    f"Новое сообщение НЕ сохранено (дубликат): {msg.id} (chat_id={chat_id}) из чата {chat_title}"
                )
        else:
            logger.warning(
                f"Не удалось определить chat_id для сообщения {msg.id} из чата {chat_title}. Сообщение не сохранено."
            )
        
    except Exception as e:
        logger.error(f"Ошибка при обработке нового сообщения: {e}")


async def main():
    """
    Главная функция для запуска Telegram клиента.
    """
    try:
        # Подключение к Telegram
        logger.info("Подключение к Telegram...")
        await client.start()
        
        # Проверка авторизации
        if not await client.is_user_authorized():
            logger.info("Авторизация не пройдена. Начало процесса авторизации...")
            phone = input("Введите номер телефона (в формате +79991234567): ")
            await client.send_code_request(phone)
            
            code = input("Введите код подтверждения из Telegram: ")
            try:
                await client.sign_in(phone, code)
            except SessionPasswordNeededError:
                password = input("Введите пароль двухфакторной аутентификации: ")
                await client.sign_in(password=password)
        
        logger.info("Успешно подключено к Telegram")
        
        # Инициализация базы данных
        init_db()
        logger.info("База данных инициализирована")

        # Запуск слушателя новых сообщений
        print("\nСлушатель новых сообщений запущен. Нажмите Ctrl+C для остановки.")
        print("Все новые сообщения будут сохраняться в базу данных и выводиться в консоль.")
        logger.info("Слушатель новых сообщений запущен")
        
        # Ожидание новых сообщений
        await client.run_until_disconnected()
        
    except FloodWaitError as e:
        logger.warning(f"FloodWait: необходимо подождать {e.seconds} секунд")
        await asyncio.sleep(e.seconds)
    except KeyboardInterrupt:
        logger.info("Остановка клиента по запросу пользователя...")
    except Exception as e:
        logger.error(f"Критическая ошибка: {e}")
        raise
    finally:
        await client.disconnect()
        logger.info("Клиент отключен")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nПрограмма остановлена пользователем.")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Фатальная ошибка: {e}")
        sys.exit(1)
