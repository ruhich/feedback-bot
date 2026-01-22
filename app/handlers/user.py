import logging
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command
from sqlalchemy.orm import Session
from app.database.queries import get_or_create_user, save_message, log_action, get_active_channels
from app.database.db import SessionLocal
from app.config import GROUP_ID

logger = logging.getLogger(__name__)

router = Router()


@router.message(Command("start", "help"))
async def cmd_start(message: Message):
    db = SessionLocal()
    try:
        user = get_or_create_user(
            db,
            message.from_user.id,
            message.from_user.username,
            message.from_user.first_name,
            message.from_user.last_name
        )
        
        welcome_text = (
            "👋 Добро пожаловать в бота обратной связи!\n\n"
            "Просто напишите ваше сообщение, и оно будет отправлено администраторам.\n\n"
            "Доступные команды:\n"
            "/start - Начать работу с ботом\n"
            "/help - Показать справку"
        )
        
        await message.answer(welcome_text)
    finally:
        db.close()


@router.callback_query(F.data == "check_subscription")
async def check_subscription_callback(callback: CallbackQuery):
    """Проверка подписки после нажатия кнопки"""
    db = SessionLocal()
    try:
        channels = get_active_channels(db)
        
        if not channels:
            await callback.answer("✅ Проверка подписки отключена", show_alert=True)
            await callback.message.delete()
            return
        
        not_subscribed = []
        for channel in channels:
            try:
                chat_id_for_check = None
                if channel.channel_id.startswith("https://") or channel.channel_id.startswith("http://"):
                    try:
                        chat = await callback.bot.get_chat(channel.channel_id)
                        chat_id_for_check = chat.id
                    except Exception:
                        not_subscribed.append(channel)
                        continue
                elif channel.channel_username and (channel.channel_username.startswith("https://") or 
                                                   channel.channel_username.startswith("http://")):
                    try:
                        chat = await callback.bot.get_chat(channel.channel_username)
                        chat_id_for_check = chat.id
                    except Exception:
                        not_subscribed.append(channel)
                        continue
                elif channel.channel_username and not channel.channel_username.startswith("-"):
                    chat_id_for_check = f"@{channel.channel_username.replace('@', '')}"
                else:
                    chat_id_for_check = channel.channel_id
                
                if chat_id_for_check:
                    member = await callback.bot.get_chat_member(
                        chat_id=chat_id_for_check,
                        user_id=callback.from_user.id
                    )
                    if member.status in ["left", "kicked"]:
                        not_subscribed.append(channel)
            except Exception as e:
                logger.debug(f"Не удалось проверить подписку на канал {channel.channel_id}: {str(e)}")
                not_subscribed.append(channel)
        
        if not_subscribed:
            await callback.answer(
                "❌ Вы не подписаны на все необходимые каналы!",
                show_alert=True
            )
        else:
            await callback.answer("✅ Спасибо за подписку!", show_alert=True)
            await callback.message.delete()
    finally:
        db.close()


@router.message()
async def handle_user_message(message: Message):

    if message.text and message.text.startswith('/'):
        return
    
    db = SessionLocal()
    try:
        user = get_or_create_user(
            db,
            message.from_user.id,
            message.from_user.username,
            message.from_user.first_name,
            message.from_user.last_name
        )
        
        user_info = (
            f"👤 <b>Пользователь:</b>\n"
            f"ID: <code>{user.id}</code>\n"
            f"Username: @{user.username or 'не указан'}\n"
            f"Имя: {user.first_name or 'не указано'}\n"
            f"Фамилия: {user.last_name or 'не указана'}\n\n"
        )
        
        if message.text:
            text_to_send = user_info + f"💬 <b>Сообщение:</b>\n{message.text}"
            sent_message = await message.bot.send_message(
                chat_id=GROUP_ID,
                text=text_to_send,
                parse_mode="HTML"
            )
        elif message.photo or message.video or message.document or message.audio or message.voice:
            caption = message.caption or "💬 <b>Медиа файл</b>"
            text_to_send = user_info + f"💬 <b>Сообщение:</b>\n{caption}"
            
            text_msg = await message.bot.send_message(
                chat_id=GROUP_ID,
                text=text_to_send,
                parse_mode="HTML"
            )
            
            if message.photo:
                sent_message = await message.bot.send_photo(
                    chat_id=GROUP_ID,
                    photo=message.photo[-1].file_id,
                    caption=f"ID сообщения: {message.message_id}"
                )
            elif message.video:
                sent_message = await message.bot.send_video(
                    chat_id=GROUP_ID,
                    video=message.video.file_id,
                    caption=f"ID сообщения: {message.message_id}"
                )
            elif message.document:
                sent_message = await message.bot.send_document(
                    chat_id=GROUP_ID,
                    document=message.document.file_id,
                    caption=f"ID сообщения: {message.message_id}"
                )
            elif message.audio:
                sent_message = await message.bot.send_audio(
                    chat_id=GROUP_ID,
                    audio=message.audio.file_id,
                    caption=f"ID сообщения: {message.message_id}"
                )
            elif message.voice:
                sent_message = await message.bot.send_voice(
                    chat_id=GROUP_ID,
                    voice=message.voice.file_id,
                    caption=f"ID сообщения: {message.message_id}"
                )
            else:
                sent_message = text_msg
        else:
            text_to_send = user_info + "💬 <b>Сообщение:</b> [Неподдерживаемый тип]"
            sent_message = await message.bot.send_message(
                chat_id=GROUP_ID,
                text=text_to_send,
                parse_mode="HTML"
            )
        
        save_message(
            db,
            user_id=user.id,
            message_id=message.message_id,
            group_message_id=sent_message.message_id,
            text=message.text or message.caption
        )
        
        log_action(db, user_id=user.id, action="message_sent")
        
        await message.answer(
            "✅ Спасибо за ваше сообщение! Мы получили его и скоро ответим."
        )
        
    except Exception as e:
        await message.answer(
            "❌ Произошла ошибка при отправке сообщения. Попробуйте позже."
        )
    finally:
        db.close()


