"""
Скрипт для очистки базы данных Telegram сообщений.
Используйте этот скрипт, если хотите очистить базу данных и начать сбор данных заново.
"""

import sys
from db import clear_database, delete_database, get_message_count

def main():
    """
    Основная функция для очистки базы данных.
    """
    print("=" * 50)
    print("Очистка базы данных Telegram сообщений")
    print("=" * 50)
    
    # Показываем текущее количество сообщений
    current_count = get_message_count()
    print(f"\nТекущее количество сообщений в базе: {current_count}")
    
    if current_count == 0:
        print("\nБаза данных уже пуста.")
        return
    
    # Выбор действия
    print("\nВыберите действие:")
    print("1. Очистить все сообщения (оставить структуру таблицы)")
    print("2. Полностью удалить файл базы данных")
    print("3. Отмена")
    
    choice = input("\nВведите номер действия (1-3): ").strip()
    
    if choice == "1":
        print("\nОчистка базы данных...")
        if clear_database():
            print("✓ База данных успешно очищена!")
            print(f"Теперь в базе {get_message_count()} сообщений")
        else:
            print("✗ Ошибка при очистке базы данных")
            sys.exit(1)
    
    elif choice == "2":
        confirm = input("\nВы уверены, что хотите полностью удалить файл базы данных? (yes/no): ").strip().lower()
        if confirm in ['yes', 'y', 'да', 'д']:
            print("\nУдаление файла базы данных...")
            if delete_database():
                print("✓ Файл базы данных успешно удален!")
                print("При следующем запуске main.py база данных будет создана заново.")
            else:
                print("✗ Ошибка при удалении файла базы данных")
                sys.exit(1)
        else:
            print("Отменено.")
    
    elif choice == "3":
        print("Отменено.")
    
    else:
        print("Неверный выбор. Отменено.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\nОперация прервана пользователем.")
        sys.exit(0)
    except Exception as e:
        print(f"\nПроизошла ошибка: {e}")
        sys.exit(1)
