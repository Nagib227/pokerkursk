"""
Скрипт для хеширования пароля админа
Использование: python hash_password.py <новый_пароль>
Или запустите без аргументов для интерактивного ввода
"""
import bcrypt
import sys
import os

def hash_password(password: str) -> str:
    """Хеширование пароля с использованием bcrypt"""
    # Генерируем соль и хешируем пароль
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')

def main():
    if len(sys.argv) > 1:
        password = sys.argv[1]
    else:
        password = input("Введите новый пароль админа: ")
        if not password:
            print("Пароль не может быть пустым!")
            sys.exit(1)
    
    # Хешируем пароль
    hashed_password = hash_password(password)
    
    # Сохраняем в файл
    password_file = "admin_password_hash.txt"
    with open(password_file, 'w') as f:
        f.write(hashed_password)
    
    print(f"✓ Пароль успешно захеширован и сохранен в {password_file}")
    print("⚠️  Удалите старый файл admin_password.txt если он существует")
    print("⚠️  Не коммитьте admin_password_hash.txt в Git!")

if __name__ == "__main__":
    main()
