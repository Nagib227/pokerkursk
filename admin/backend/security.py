"""
Модуль безопасности для защиты от XSS и других атак
"""
import html
import re
from datetime import datetime, timedelta

def escape_html(text):
    """Экранирование HTML для защиты от XSS"""
    if text is None:
        return ""
    return html.escape(str(text))

def sanitize_input(text, max_length=1000):
    """Очистка и валидация входных данных"""
    if not text:
        return ""
    text = str(text).strip()
    if len(text) > max_length:
        text = text[:max_length]
    return escape_html(text)

def validate_tournament_name(name):
    """Валидация названия турнира"""
    if not name or len(name.strip()) == 0:
        raise ValueError("Название турнира не может быть пустым")
    if len(name) > 200:
        raise ValueError("Название турнира слишком длинное")
    return sanitize_input(name, 200)

def validate_nickname(nickname):
    """Валидация никнейма"""
    if not nickname or len(nickname.strip()) == 0:
        raise ValueError("Никнейм не может быть пустым")
    if len(nickname) > 50:
        raise ValueError("Никнейм слишком длинный")
    # Разрешаем только буквы, цифры, пробелы и некоторые символы
    if not re.match(r'^[a-zA-Zа-яА-ЯёЁ0-9\s_\-\.]+$', nickname):
        raise ValueError("Никнейм содержит недопустимые символы")
    return sanitize_input(nickname, 50)

def validate_url(url):
    """Валидация URL для аватара"""
    if not url:
        return None
    url = str(url).strip()
    if len(url) > 500:
        raise ValueError("URL слишком длинный")
    # Простая проверка формата URL
    if not url.startswith(('http://', 'https://')):
        raise ValueError("Некорректный формат URL")
    return url
