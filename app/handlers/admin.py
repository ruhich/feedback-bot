import logging
from aiogram import Router, F, Bot
from aiogram.types import Message, CallbackQuery, ChatJoinRequest
from aiogram.filters import Command
from sqlalchemy.orm import Session
from app.database.queries import (
    get_message_by_group_id, ban_user, unban_user, get_banned_users,
    get_active_channels, add_channel, remove_channel, get_all_channels,
    get_logs, get_user_logs, get_or_create_user, log_action
)
from app.database.db import SessionLocal
from app.database.models import Channel
from app.config import MAIN_ADMIN_ID, GROUP_ID
from app.keyboards.admin_keyboard import (
    get_admin_keyboard, get_channels_keyboard, get_banned_users_keyboard
)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
import re

logger = logging.getLogger(__name__)

router = Router()


class AddChannelStates(StatesGroup):
    waiting_for_channel = State()


def is_main_admin(user_id: int) -> bool:
    """Проверка, является ли пользователь главным админом"""
    return user_id == MAIN_ADMIN_ID


@router.message(Command("ban"))
async def cmd_ban(message: Message):
    """Команда /ban для бана пользователя"""
    if not is_main_admin(message.from_user.id):
        return
    
    if message.chat.id != GROUP_ID or not message.reply_to_message:
        return
    
    db = SessionLocal()
    try:
        group_message = get_message_by_group_id(db, message.reply_to_message.message_id)
        
        if not group_message:
            await message.reply("❌ Не удалось найти сообщение в базе данных.")
            return
        
        user_id = group_message.user_id
        
        reason = message.text.replace("/ban", "").strip()
        if not reason:
            reason = "Не указана"
        
        ban_user(db, user_id, reason=reason, admin_id=message.from_user.id)
        
        await message.reply(f"✅ Пользователь {user_id} забанен. Причина: {reason}")
        
        try:
            await message.bot.send_message(
                chat_id=user_id,
                text=f"🚫 Вы были заблокированы администратором.\nПричина: {reason}"
            )
        except Exception:
            pass
            
    finally:
        db.close()


@router.message(Command("unban"))
async def cmd_unban(message: Message):
    """Команда /unban для разбана пользователя"""
    if not is_main_admin(message.from_user.id):
        return
    
    if message.chat.id != GROUP_ID or not message.reply_to_message:
        return
    
    db = SessionLocal()
    try:
        group_message = get_message_by_group_id(db, message.reply_to_message.message_id)
        
        if not group_message:
            await message.reply("❌ Не удалось найти сообщение в базе данных.")
            return
        
        user_id = group_message.user_id
        
        unban_user(db, user_id, admin_id=message.from_user.id)
        
        await message.reply(f"✅ Пользователь {user_id} разбанен.")
        
        try:
            await message.bot.send_message(
                chat_id=user_id,
                text="✅ Ваш доступ к боту восстановлен."
            )
        except Exception:
            pass
            
    finally:
        db.close()


@router.message(Command("admin"))
async def cmd_admin(message: Message):
    """Команда /admin для открытия админ-панели"""
    if not is_main_admin(message.from_user.id):
        await message.answer("❌ У вас нет доступа к админ-панели.")
        return
    
    await message.answer(
        "🔧 <b>Админ-панель</b>\n\nВыберите действие:",
        reply_markup=get_admin_keyboard(),
        parse_mode="HTML"
    )


@router.message(F.chat.id == GROUP_ID, F.reply_to_message)
async def handle_group_reply(message: Message):
    """Обработка ответов на сообщения в группе"""
    db = SessionLocal()
    try:
        group_message = get_message_by_group_id(db, message.reply_to_message.message_id)
        
        if not group_message:
            return
        
        user_id = group_message.user_id
        
        try:
            if message.text:
                reply_text = f"💬 <b>Ответ от администратора:</b>\n\n{message.text}"
                await message.bot.send_message(
                    chat_id=user_id,
                    text=reply_text,
                    parse_mode="HTML"
                )
            elif message.caption:
                reply_text = f"💬 <b>Ответ от администратора:</b>\n\n{message.caption}"
                await message.bot.send_message(
                    chat_id=user_id,
                    text=reply_text,
                    parse_mode="HTML"
                )
                await message.copy_to(chat_id=user_id)
            elif message.photo or message.video or message.document or message.audio or message.voice:
                reply_text = "💬 <b>Ответ от администратора:</b>\n\n[Медиа файл]"
                await message.bot.send_message(
                    chat_id=user_id,
                    text=reply_text,
                    parse_mode="HTML"
                )
                await message.copy_to(chat_id=user_id)
            else:
                reply_text = "💬 <b>Ответ от администратора:</b>\n\n[Сообщение]"
                await message.bot.send_message(
                    chat_id=user_id,
                    text=reply_text,
                    parse_mode="HTML"
                )
            
            log_action(db, user_id=user_id, admin_id=message.from_user.id, action="admin_reply")
            
        except Exception as e:
            await message.reply(f"❌ Не удалось отправить сообщение пользователю: {str(e)}")
            
    finally:
        db.close()



@router.callback_query(F.data == "admin_panel")
async def admin_panel_callback(callback: CallbackQuery):
    """Вернуться в админ-панель"""
    if not is_main_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    await callback.message.edit_text(
        "🔧 <b>Админ-панель</b>\n\nВыберите действие:",
        reply_markup=get_admin_keyboard(),
        parse_mode="HTML"
    )


@router.callback_query(F.data == "admin_banned_users")
async def admin_banned_users_callback(callback: CallbackQuery):
    """Показать список забаненных пользователей"""
    if not is_main_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    db = SessionLocal()
    try:
        banned_users = get_banned_users(db)
        
        if not banned_users:
            await callback.message.edit_text(
                "📋 <b>Забаненные пользователи</b>\n\nСписок пуст.",
                reply_markup=get_admin_keyboard(),
                parse_mode="HTML"
            )
        else:
            await callback.message.edit_text(
                f"📋 <b>Забаненные пользователи</b>\n\nВсего: {len(banned_users)}",
                reply_markup=get_banned_users_keyboard(banned_users, page=0),
                parse_mode="HTML"
            )
    finally:
        db.close()


@router.callback_query(F.data.startswith("banned_page_"))
async def banned_users_page_callback(callback: CallbackQuery):
    """Навигация по страницам забаненных пользователей"""
    if not is_main_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    page = int(callback.data.split("_")[-1])
    
    db = SessionLocal()
    try:
        banned_users = get_banned_users(db)
        await callback.message.edit_reply_markup(
            reply_markup=get_banned_users_keyboard(banned_users, page=page)
        )
    finally:
        db.close()


@router.callback_query(F.data.startswith("user_unban_"))
async def user_unban_callback(callback: CallbackQuery):
    """Разбанить пользователя"""
    if not is_main_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    user_id = int(callback.data.split("_")[-1])
    
    db = SessionLocal()
    try:
        unban_user(db, user_id, admin_id=callback.from_user.id)
        await callback.answer("✅ Пользователь разбанен", show_alert=True)
        
        banned_users = get_banned_users(db)
        if banned_users:
            await callback.message.edit_reply_markup(
                reply_markup=get_banned_users_keyboard(banned_users, page=0)
            )
        else:
            await callback.message.edit_text(
                "📋 <b>Забаненные пользователи</b>\n\nСписок пуст.",
                reply_markup=get_admin_keyboard(),
                parse_mode="HTML"
            )
    finally:
        db.close()


@router.callback_query(F.data.startswith("user_info_"))
async def user_info_callback(callback: CallbackQuery):
    """Информация о пользователе"""
    if not is_main_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    user_id = int(callback.data.split("_")[-1])
    
    db = SessionLocal()
    try:
        user = get_or_create_user(db, user_id)
        logs = get_user_logs(db, user_id, limit=10)
        
        info_text = (
            f"👤 <b>Информация о пользователе</b>\n\n"
            f"ID: <code>{user.id}</code>\n"
            f"Username: @{user.username or 'не указан'}\n"
            f"Имя: {user.first_name or 'не указано'}\n"
            f"Фамилия: {user.last_name or 'не указана'}\n"
            f"Забанен: {'Да' if user.is_banned else 'Нет'}\n"
            f"Причина бана: {user.ban_reason or 'не указана'}\n\n"
            f"<b>Последние действия:</b>\n"
        )
        
        for log in logs[:5]:
            info_text += f"• {log.action} - {log.created_at.strftime('%Y-%m-%d %H:%M')}\n"
        
        await callback.message.edit_text(
            info_text,
            parse_mode="HTML"
        )
    finally:
        db.close()


@router.callback_query(F.data == "admin_logs")
async def admin_logs_callback(callback: CallbackQuery):
    """Показать логи"""
    if not is_main_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    db = SessionLocal()
    try:
        logs = get_logs(db, limit=50)
        
        if not logs:
            await callback.message.edit_text(
                "📊 <b>Логи</b>\n\nЛоги отсутствуют.",
                reply_markup=get_admin_keyboard(),
                parse_mode="HTML"
            )
        else:
            logs_text = "📊 <b>Последние логи (50)</b>\n\n"
            for log in logs[:20]:  
                user_info = f"User {log.user_id}" if log.user_id else "System"
                admin_info = f"Admin {log.admin_id}" if log.admin_id else ""
                logs_text += (
                    f"• {log.action} | {user_info} {admin_info} | "
                    f"{log.created_at.strftime('%Y-%m-%d %H:%M')}\n"
                )
            
            if len(logs) > 20:
                logs_text += f"\n... и еще {len(logs) - 20} записей"
            
            await callback.message.edit_text(
                logs_text,
                parse_mode="HTML"
            )
    finally:
        db.close()


@router.callback_query(F.data == "admin_channels")
async def admin_channels_callback(callback: CallbackQuery):
    """Управление каналами"""
    if not is_main_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    db = SessionLocal()
    try:
        channels = get_all_channels(db)
        
        if not channels:
            await callback.message.edit_text(
                "📢 <b>Управление каналами</b>\n\nКаналы не добавлены.",
                reply_markup=get_admin_keyboard(),
                parse_mode="HTML"
            )
        else:
            await callback.message.edit_text(
                f"📢 <b>Управление каналами</b>\n\nВсего каналов: {len(channels)}",
                reply_markup=get_channels_keyboard(channels),
                parse_mode="HTML"
            )
    finally:
        db.close()


@router.callback_query(F.data == "admin_add_channel")
async def admin_add_channel_callback(callback: CallbackQuery, state: FSMContext):
    """Добавить канал"""
    if not is_main_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    await callback.message.edit_text(
        "➕ <b>Добавить канал</b>\n\n"
        "Отправьте мне:\n"
        "1. Ссылку на канал (например: @channel или https://t.me/channel)\n"
        "2. Ссылку-приглашение на приватный канал (https://t.me/+...)\n"
        "3. Или перешлите сообщение из канала\n\n"
        "Для приватных каналов бот автоматически будет принимать заявки на вступление.\n\n"
        "Или нажмите /cancel для отмены",
        parse_mode="HTML"
    )
    await state.set_state(AddChannelStates.waiting_for_channel)


@router.message(AddChannelStates.waiting_for_channel, Command("cancel"))
async def cancel_add_channel(message: Message, state: FSMContext):
    """Отмена добавления канала"""
    await state.clear()
    await message.answer("❌ Добавление канала отменено.")


@router.message(AddChannelStates.waiting_for_channel)
async def process_add_channel(message: Message, state: FSMContext, bot: Bot):
    """Обработка добавления канала"""
    if not is_main_admin(message.from_user.id):
        await state.clear()
        return
    
    db = SessionLocal()
    try:
        channel_id = None
        channel_username = None
        channel_title = None
        
        if message.forward_from_chat:
            channel_id = str(message.forward_from_chat.id)
            channel_username = message.forward_from_chat.username
            channel_title = message.forward_from_chat.title
        elif message.text:
            text = message.text.strip()
            if text.startswith("@"):
                channel_username = text.replace("@", "")
                try:
                    chat = await bot.get_chat(f"@{channel_username}")
                    channel_id = str(chat.id)
                    channel_title = chat.title
                except Exception:
                    await message.answer("❌ Не удалось найти канал. Проверьте правильность ссылки.")
                    return
            elif "t.me/" in text:
                if "t.me/+" in text:
                    invite_match = re.search(r't\.me/(\+[A-Za-z0-9_-]+)', text)
                    if invite_match:
                        invite_link = f"https://t.me/{invite_match.group(1)}"
                        try:
                            try:
                                chat = await bot.get_chat(invite_link)
                                channel_id = str(chat.id)
                                channel_title = chat.title
                                
                                add_channel(db, channel_id, invite_link, channel_title or "Приватный канал")
                                await message.answer(
                                    f"✅ Приватный канал добавлен!\n\n"
                                    f"ID: {channel_id}\n"
                                    f"Название: {channel_title or 'не указано'}\n"
                                    f"Ссылка-приглашение: {invite_link}\n\n"
                                    f"⚠️ Убедитесь, что:\n"
                                    f"1. Бот является администратором канала\n"
                                    f"2. Бот имеет право 'Добавлять участников'\n"
                                    f"3. Заявки на вступление будут приниматься автоматически"
                                )
                            except Exception:
                                add_channel(db, invite_link, invite_link, "Приватный канал (по ссылке)")
                                await message.answer(
                                    f"✅ Ссылка-приглашение сохранена!\n\n"
                                    f"Ссылка: {invite_link}\n\n"
                                    f"⚠️ Для приватных каналов:\n"
                                    f"1. Убедитесь, что бот является администратором канала\n"
                                    f"2. Бот должен иметь право 'Добавлять участников'\n"
                                    f"3. Заявки на вступление будут приниматься автоматически\n\n"
                                    f"После того, как пользователь отправит заявку через эту ссылку, "
                                    f"бот автоматически её примет и обновит информацию о канале."
                                )
                            await state.clear()
                            return
                        except Exception as e:
                            await message.answer(
                                f"⚠️ Ссылка-приглашение сохранена, но произошла ошибка: {str(e)}\n\n"
                                f"Убедитесь, что бот является администратором канала с правом 'Добавлять участников'."
                            )
                            add_channel(db, invite_link, invite_link, "Приватный канал (по ссылке)")
                            await state.clear()
                            return
                    else:
                        await message.answer("❌ Неверный формат ссылки-приглашения. Используйте https://t.me/+...")
                        return
                else:
                    match = re.search(r't\.me/(\w+)', text)
                    if match:
                        channel_username = match.group(1)
                        try:
                            chat = await bot.get_chat(f"@{channel_username}")
                            channel_id = str(chat.id)
                            channel_title = chat.title
                        except Exception:
                            await message.answer("❌ Не удалось найти канал. Проверьте правильность ссылки.")
                            return
                    else:
                        await message.answer("❌ Неверный формат ссылки. Используйте @channel или https://t.me/channel")
                        return
            else:
                channel_username = text.replace("@", "")
                try:
                    chat = await bot.get_chat(f"@{channel_username}")
                    channel_id = str(chat.id)
                    channel_title = chat.title
                except Exception:
                    await message.answer("❌ Не удалось найти канал. Проверьте правильность ссылки.")
                    return
        
        if channel_id:
            add_channel(db, channel_id, channel_username, channel_title)
            await message.answer(
                f"✅ Канал добавлен!\n\n"
                f"ID: {channel_id}\n"
                f"Username: @{channel_username or 'не указан'}\n"
                f"Название: {channel_title or 'не указано'}"
            )
        else:
            await message.answer("❌ Не удалось определить канал. Попробуйте еще раз.")
        
        await state.clear()
    finally:
        db.close()


@router.callback_query(F.data.startswith("channel_delete_"))
async def channel_delete_callback(callback: CallbackQuery):
    """Удалить канал"""
    if not is_main_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    channel_id = int(callback.data.split("_")[-1])
    
    db = SessionLocal()
    try:
        channel = db.query(Channel).filter(Channel.id == channel_id).first()
        if channel:
            remove_channel(db, channel.channel_id)
            await callback.answer("✅ Канал удален", show_alert=True)
            
            channels = get_all_channels(db)
            if channels:
                await callback.message.edit_reply_markup(
                    reply_markup=get_channels_keyboard(channels)
                )
            else:
                await callback.message.edit_text(
                    "📢 <b>Управление каналами</b>\n\nКаналы не добавлены.",
                    reply_markup=get_admin_keyboard(),
                    parse_mode="HTML"
                )
    finally:
        db.close()


@router.callback_query(F.data == "admin_disable_subscription")
async def admin_disable_subscription_callback(callback: CallbackQuery):
    """Отключить проверку подписки"""
    if not is_main_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    db = SessionLocal()
    try:
        from app.database.models import Channel
        channels = db.query(Channel).all()
        for channel in channels:
            channel.is_active = False
        db.commit()
        
        await callback.answer("✅ Проверка подписки отключена", show_alert=True)
    finally:
        db.close()


@router.callback_query(F.data == "admin_enable_subscription")
async def admin_enable_subscription_callback(callback: CallbackQuery):
    """Включить проверку подписки"""
    if not is_main_admin(callback.from_user.id):
        await callback.answer("❌ Нет доступа", show_alert=True)
        return
    
    await callback.answer(
        "ℹ️ Для включения проверки подписки добавьте каналы через 'Управление каналами'",
        show_alert=True
    )


@router.chat_join_request()
async def handle_chat_join_request(chat_join_request: ChatJoinRequest, bot: Bot):
    """Автоматическое принятие заявок на вступление в приватные каналы"""
    db = SessionLocal()
    try:
        from app.database.queries import get_all_channels
        
        channels = get_all_channels(db)
        
        chat_id = str(chat_join_request.chat.id)
        invite_link_obj = chat_join_request.invite_link
        invite_link = invite_link_obj.invite_link if invite_link_obj else None
        
        normalized_chat_id = chat_id.replace("-100", "") if chat_id.startswith("-100") else chat_id
        
        channel_found = False
        matched_channel = None
        
        for channel in channels:
            if not channel.is_active:
                continue
                
            channel_id_normalized = channel.channel_id.replace("-100", "") if channel.channel_id.startswith("-100") else channel.channel_id
            
            if (channel.channel_id == chat_id or 
                channel_id_normalized == normalized_chat_id or
                channel.channel_id == f"-100{normalized_chat_id}"):
                channel_found = True
                matched_channel = channel
                break
            
            if invite_link:
                if (channel.channel_id == invite_link or 
                    channel.channel_username == invite_link or
                    invite_link in channel.channel_id or
                    invite_link in (channel.channel_username or "")):
                    channel_found = True
                    matched_channel = channel
                    break
        
        if channel_found:
            try:
                await chat_join_request.approve()
                
                if matched_channel and (matched_channel.channel_id.startswith("https://") or 
                                       matched_channel.channel_id.startswith("http://")):
                    matched_channel.channel_id = chat_id
                    if not matched_channel.channel_title or matched_channel.channel_title == "Приватный канал (по ссылке)":
                        matched_channel.channel_title = chat_join_request.chat.title or "Приватный канал"
                    db.commit()
                
                log_action(
                    db,
                    user_id=chat_join_request.from_user.id,
                    action="join_request_approved",
                    reason=f"Channel: {chat_join_request.chat.title or chat_id}"
                )
                
                logger.info(
                    f"✅ Автоматически принята заявка на вступление: "
                    f"User {chat_join_request.from_user.id} ({chat_join_request.from_user.username or 'без username'}) "
                    f"-> Channel {chat_id} ({chat_join_request.chat.title or 'без названия'})"
                )
            except Exception as e:
                error_msg = str(e)
                logger.error(
                    f"❌ Не удалось принять заявку на вступление: {error_msg}\n"
                    f"User: {chat_join_request.from_user.id}, Channel: {chat_id}"
                )
                log_action(
                    db,
                    user_id=chat_join_request.from_user.id,
                    action="join_request_failed",
                    reason=f"Error: {error_msg}"
                )
        else:
            logger.debug(
                f"Заявка на вступление в канал {chat_id} не обработана "
                f"(канал не найден в списке отслеживаемых)"
            )
    except Exception as e:
        logger.error(f"Ошибка при обработке заявки на вступление: {str(e)}")
    finally:
        db.close()
