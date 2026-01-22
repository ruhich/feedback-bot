from typing import Callable, Dict, Any, Awaitable
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message
from aiogram.fsm.context import FSMContext
from sqlalchemy.orm import Session
from app.database.queries import is_user_banned
from app.database.db import SessionLocal


class BanCheckMiddleware(BaseMiddleware):
    
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        if isinstance(event, Message) and event.from_user:
            user_id = event.from_user.id
            
            db = SessionLocal()
            try:
                if is_user_banned(db, user_id):
                    await event.answer(
                        "🚫 Доступ к боту заблокирован. "
                        "Если вы считаете, что это ошибка, свяжитесь с администратором."
                    )
                    return
            finally:
                db.close()
        
        return await handler(event, data)
