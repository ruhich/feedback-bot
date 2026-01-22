import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from app.config import BOT_TOKEN
from app.database.db import init_db
from app.middlewares import AntiFloodMiddleware, BanCheckMiddleware, SubscriptionCheckMiddleware
from app.handlers import user_router, admin_router

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


async def set_bot_commands(bot: Bot):
    commands = [
        BotCommand(command="start", description="Начать работу с ботом"),
        BotCommand(command="help", description="Показать справку"),
        BotCommand(command="admin", description="Админ-панель (только для админа)"),
    ]
    await bot.set_my_commands(commands)


async def main():
    if not BOT_TOKEN:
        logger.error("BOT_TOKEN не установлен! Проверьте файл .env")
        return
    
    init_db()
    logger.info("База данных инициализирована")
    
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())
    
    dp.message.middleware(AntiFloodMiddleware())
    dp.message.middleware(BanCheckMiddleware())
    dp.message.middleware(SubscriptionCheckMiddleware())
    
    dp.include_router(admin_router)
    dp.include_router(user_router)
    
    await set_bot_commands(bot)
    
    logger.info("Бот запущен и готов к работе")
    
    await dp.start_polling(
        bot,
        allowed_updates=dp.resolve_used_update_types() + ["chat_join_request"]
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Бот остановлен")
