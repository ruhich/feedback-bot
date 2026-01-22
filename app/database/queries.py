from sqlalchemy.orm import Session
from sqlalchemy import desc
from datetime import datetime
from app.database.models import User, Channel, Message, Log
from typing import Optional, List


def get_or_create_user(db: Session, user_id: int, username: str = None, 
                      first_name: str = None, last_name: str = None) -> User:
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        user = User(
            id=user_id,
            username=username,
            first_name=first_name,
            last_name=last_name
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    else:
        if username:
            user.username = username
        if first_name:
            user.first_name = first_name
        if last_name:
            user.last_name = last_name
        db.commit()
    return user


def ban_user(db: Session, user_id: int, reason: str = None, admin_id: int = None):
    user = get_or_create_user(db, user_id)
    user.is_banned = True
    user.ban_reason = reason
    user.banned_at = datetime.utcnow()
    db.commit()
    
    log_action(db, user_id=user_id, admin_id=admin_id, action="ban", reason=reason)


def unban_user(db: Session, user_id: int, admin_id: int = None):
    user = db.query(User).filter(User.id == user_id).first()
    if user:
        user.is_banned = False
        user.ban_reason = None
        user.banned_at = None
        db.commit()
        
        log_action(db, user_id=user_id, admin_id=admin_id, action="unban")


def is_user_banned(db: Session, user_id: int) -> bool:
    user = db.query(User).filter(User.id == user_id).first()
    return user.is_banned if user else False


def get_banned_users(db: Session) -> List[User]:
    return db.query(User).filter(User.is_banned == True).all()


def add_channel(db: Session, channel_id: str, channel_username: str = None, 
                channel_title: str = None) -> Channel:
    channel = db.query(Channel).filter(Channel.channel_id == channel_id).first()
    if not channel:
        channel = Channel(
            channel_id=channel_id,
            channel_username=channel_username,
            channel_title=channel_title
        )
        db.add(channel)
        db.commit()
        db.refresh(channel)
    return channel


def get_active_channels(db: Session) -> List[Channel]:
    return db.query(Channel).filter(Channel.is_active == True).all()


def remove_channel(db: Session, channel_id: str):
    channel = db.query(Channel).filter(Channel.channel_id == channel_id).first()
    if channel:
        channel.is_active = False
        db.commit()


def get_all_channels(db: Session) -> List[Channel]:
    return db.query(Channel).all()


def save_message(db: Session, user_id: int, message_id: int, 
                group_message_id: int = None, text: str = None) -> Message:
    message = Message(
        user_id=user_id,
        message_id=message_id,
        group_message_id=group_message_id,
        text=text
    )
    db.add(message)
    db.commit()
    db.refresh(message)
    return message


def get_message_by_group_id(db: Session, group_message_id: int) -> Optional[Message]:
    return db.query(Message).filter(Message.group_message_id == group_message_id).first()


def log_action(db: Session, user_id: int = None, admin_id: int = None, 
              action: str = None, reason: str = None):
    log = Log(
        user_id=user_id,
        admin_id=admin_id,
        action=action,
        reason=reason
    )
    db.add(log)
    db.commit()


def get_logs(db: Session, limit: int = 100) -> List[Log]:
    return db.query(Log).order_by(desc(Log.created_at)).limit(limit).all()


def get_user_logs(db: Session, user_id: int, limit: int = 50) -> List[Log]:
    return db.query(Log).filter(Log.user_id == user_id).order_by(desc(Log.created_at)).limit(limit).all()
