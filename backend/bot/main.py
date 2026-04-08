"""
Точка входа для Telegram бота PockerKursk
"""
import os
import logging
from pathlib import Path
from dotenv import load_dotenv
from telegram.ext import Application, CommandHandler
from bot.handlers import start_command, help_command

# Настройка логирования
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)


# Получение токена бота из переменной окружения
BOT_TOKEN = "8230718599:AAG4j1tLC2KJESimKsEODuJhhy8PBLjoLkI"
# URL мини-приложения
MINI_APP_URL = 'https://pokerkursk.ru'

def main() -> None:
    """Запуск бота"""
    # Создаем приложение
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Сохраняем URL мини-приложения в bot_data для использования в обработчиках
    application.bot_data['mini_app_url'] = MINI_APP_URL
    
    # Регистрируем обработчики команд
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    
    # Запускаем бота
    logger.info("Бот запущен...")
    logger.info(f"URL мини-приложения: {MINI_APP_URL}")
    application.run_polling(allowed_updates=["message"])

if __name__ == '__main__':
    main()
