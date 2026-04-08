"""
Обработчики команд Telegram бота
"""
import logging
from telegram import Update, WebAppInfo, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

logger = logging.getLogger(__name__)

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик команды /start"""
    user = update.effective_user
    
    # Получаем URL мини-приложения из контекста
    mini_app_url = context.bot_data.get('mini_app_url', 'https://pokerkursk.ru')
    
    # Создаем кнопку для открытия мини-приложения
    web_app_button = InlineKeyboardButton(
        text="🎮 Открыть приложение",
        web_app=WebAppInfo(url=mini_app_url)
    )
    
    keyboard = InlineKeyboardMarkup([[web_app_button]])
    
    welcome_message = (
        f"Привет, {user.first_name}! 👋\n\n"
        "Добро пожаловать в PockerKursk! 🎰\n\n"
        "Нажмите на кнопку ниже, чтобы открыть мини-приложение:"
    )
    
    await update.message.reply_text(
        welcome_message,
        reply_markup=keyboard
    )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик команды /help"""
    help_text = (
        "📱 Доступные команды:\n\n"
        "/start - Запустить мини-приложение\n"
        "/help - Показать эту справку\n\n"
        "Используйте кнопку в меню для быстрого доступа к приложению."
    )
    await update.message.reply_text(help_text)
