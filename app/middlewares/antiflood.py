from collections import defaultdict
from datetime import datetime, timedelta
from typing import Callable, Dict, Any, Awaitable
from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Message
from app.config import FLOOD_LIMIT


class AntiFloodMiddleware(BaseMiddleware):
    
    def __init__(self):
        self.users_messages = defaultdict(list)
    
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        if isinstance(event, Message):
            user_id = event.from_user.id
            current_time = datetime.now()
            self.users_messages[user_id] = [
                msg_time for msg_time in self.users_messages[user_id]
                if current_time - msg_time < timedelta(minutes=1)
            ]
            
            if len(self.users_messages[user_id]) >= FLOOD_LIMIT:
                await event.answer(
                    f"⚠️ Слишком много сообщений! Пожалуйста, подождите немного. "
                    f"Лимит: {FLOOD_LIMIT} сообщений в минуту."
                )
                return
            
            self.users_messages[user_id].append(current_time)
        
        return await handler(event, data)
