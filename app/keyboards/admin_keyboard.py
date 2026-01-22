from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton


def get_admin_keyboard():
    keyboard = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📋 Забаненные пользователи", callback_data="admin_banned_users"),
            InlineKeyboardButton(text="📊 Логи", callback_data="admin_logs")
        ],
        [
            InlineKeyboardButton(text="📢 Управление каналами", callback_data="admin_channels"),
            InlineKeyboardButton(text="➕ Добавить канал", callback_data="admin_add_channel")
        ],
        [
            InlineKeyboardButton(text="❌ Отключить проверку подписки", callback_data="admin_disable_subscription"),
            InlineKeyboardButton(text="✅ Включить проверку подписки", callback_data="admin_enable_subscription")
        ]
    ])
    return keyboard


def get_channels_keyboard(channels):
    buttons = []
    for channel in channels:
        buttons.append([
            InlineKeyboardButton(
                text=f"{'✅' if channel.is_active else '❌'} {channel.channel_title or channel.channel_id}",
                callback_data=f"channel_info_{channel.id}"
            )
        ])
        buttons.append([
            InlineKeyboardButton(
                text="🗑 Удалить",
                callback_data=f"channel_delete_{channel.id}"
            )
        ])
    buttons.append([InlineKeyboardButton(text="◀️ Назад", callback_data="admin_panel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_banned_users_keyboard(banned_users, page=0, per_page=10):
    buttons = []
    start = page * per_page
    end = start + per_page
    users_page = banned_users[start:end]
    
    for user in users_page:
        username = user.username or f"ID: {user.id}"
        buttons.append([
            InlineKeyboardButton(
                text=f"👤 {username}",
                callback_data=f"user_info_{user.id}"
            )
        ])
        buttons.append([
            InlineKeyboardButton(
                text="🔓 Разбанить",
                callback_data=f"user_unban_{user.id}"
            )
        ])
    
    nav_buttons = []
    if page > 0:
        nav_buttons.append(InlineKeyboardButton(text="◀️ Назад", callback_data=f"banned_page_{page-1}"))
    if end < len(banned_users):
        nav_buttons.append(InlineKeyboardButton(text="Вперед ▶️", callback_data=f"banned_page_{page+1}"))
    if nav_buttons:
        buttons.append(nav_buttons)
    
    buttons.append([InlineKeyboardButton(text="◀️ Назад в админ-панель", callback_data="admin_panel")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)
