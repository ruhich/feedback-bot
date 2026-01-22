import logging
from typing import Callable, Dict, Any, Awaitable
from aiogram import BaseMiddleware, Bot
from aiogram.types import TelegramObject, Message, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery
from sqlalchemy.orm import Session
from app.database.queries import get_active_channels
from app.database.db import SessionLocal

logger = logging.getLogger(__name__)


class SubscriptionCheckMiddleware(BaseMiddleware):
    
    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any]
    ) -> Any:
        if isinstance(event, Message) and event.from_user:
            if event.text and event.text.startswith('/'):
                return await handler(event, data)
            
            bot: Bot = data.get("bot")
            user_id = event.from_user.id
            
            db = SessionLocal()
            try:
                channels = get_active_channels(db)
                
                if channels:
                    not_subscribed = []
                    for channel in channels:
                        try:
                            chat_id_for_check = None
                            
                            if channel.channel_id.startswith("https://") or channel.channel_id.startswith("http://"):
                                try:
                                    chat = await bot.get_chat(channel.channel_id)
                                    chat_id_for_check = chat.id
                                except Exception:
                                    not_subscribed.append(channel)
                                    continue
                            elif channel.channel_username and (channel.channel_username.startswith("https://") or 
                                                               channel.channel_username.startswith("http://")):
                                try:
                                    chat = await bot.get_chat(channel.channel_username)
                                    chat_id_for_check = chat.id
                                except Exception:
                                    not_subscribed.append(channel)
                                    continue
                            elif channel.channel_username and not channel.channel_username.startswith("-"):
                                chat_id_for_check = f"@{channel.channel_username.replace('@', '')}"
                            else:
                                chat_id_for_check = channel.channel_id
                            
                            if chat_id_for_check:
                                member = await bot.get_chat_member(
                                    chat_id=chat_id_for_check,
                                    user_id=user_id
                                )
                                if member.status in ["left", "kicked"]:
                                    not_subscribed.append(channel)
                        except Exception as e:
                            logger.debug(f"Не удалось проверить подписку на канал {channel.channel_id}: {str(e)}")
                            not_subscribed.append(channel)
                    
                    if not_subscribed:
                        keyboard_buttons = []
                        for channel in not_subscribed:
                            channel_link = None
                            channel_display = channel.channel_title or channel.channel_username or channel.channel_id
                            
                            if channel.channel_id.startswith("https://") or channel.channel_id.startswith("http://"):
                                channel_link = channel.channel_id
                            elif channel.channel_username and (channel.channel_username.startswith("https://") or 
                                                              channel.channel_username.startswith("http://")):
                                channel_link = channel.channel_username
                            elif channel.channel_username and not channel.channel_username.startswith("-"):
                                username = channel.channel_username.replace("@", "")
                                channel_link = f"https://t.me/{username}"
                            elif channel.channel_id and not channel.channel_id.startswith("http"):
                                try:
                                    channel_id_clean = channel.channel_id.replace("-100", "").replace("-", "")
                                    if channel_id_clean.isdigit():
                                        channel_link = f"https://t.me/c/{channel_id_clean}"
                                except:
                                    pass
                            
                            if not channel_link:
                                continue
                            
                            keyboard_buttons.append([
                                InlineKeyboardButton(
                                    text=f"📢 {channel_display}",
                                    url=channel_link
                                )
                            ])
                        
                        if keyboard_buttons:
                            keyboard_buttons.append([
                                InlineKeyboardButton(
                                    text="✅ Я подписался",
                                    callback_data="check_subscription"
                                )
                            ])
                            
                            keyboard = InlineKeyboardMarkup(inline_keyboard=keyboard_buttons)
                            
                            await event.answer(
                                "⚠️ Для использования бота необходимо подписаться на следующие каналы:",
                                reply_markup=keyboard
                            )
                            return
                        else:
                            await event.answer(
                                "⚠️ Для использования бота необходимо подписаться на каналы, "
                                "но не удалось сформировать ссылки. Обратитесь к администратору."
                            )
                            return
            finally:
                db.close()
        
        return await handler(event, data)
