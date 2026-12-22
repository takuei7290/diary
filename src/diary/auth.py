"""ルールの段: ログインのルール（パスワードの確かめ・総当たり対策・ログインの印）"""

import hashlib
import secrets
from datetime import datetime, timedelta

from diary import passwords
from diary.clock import to_text
from diary.db import (
    add_session,
    delete_expired_sessions,
    delete_session,
    extend_session,
    find_session,
    find_user_by_login_name,
    update_login_failures,
)
from diary.errors import LoginFailedError, NotLoggedInError

MAX_FAILED_LOGINS = 5
LOCK_DURATION = timedelta(minutes=15)
SESSION_LIFETIME = timedelta(days=30)
EXTEND_INTERVAL = timedelta(days=1)


# ユーザーがいない・待たせ中のときにも同じだけ計算して、返事までの時間 をそろえるためのにせのハッシュ
DUMMY_HASH = passwords.format_hash(
    passwords.ITERATIONS, bytes(passwords.SALT_BYTES), bytes(passwords.DIGEST_BYTES)
)


def hash_token(token):
    """ログインの印を SHA-256 でハッシュにして、16 進数 64 文字で返す"""
    return hashlib.sha256(token.encode()).hexdigest()


async def authenticate(db, login_name, password, pepper, pbkdf2_func, now):
    """ログイン名とパスワードを確かめる。合えば ユーザーの行（dict） を返し、だめなら LoginFailedError を投げる"""
    user = await find_user_by_login_name(db, login_name.lower())
    if user is None:
        await passwords.verify_password(password, DUMMY_HASH, pepper, pbkdf2_func)
        raise LoginFailedError
    if datetime.fromisoformat(user["locked_until"]) > now:
        await passwords.verify_password(password, DUMMY_HASH, pepper, pbkdf2_func)
        raise LoginFailedError
    if not await passwords.verify_password(
        password, user["password_hash"], pepper, pbkdf2_func
    ):
        failed_count = user["failed_login_count"] + 1
        if failed_count >= MAX_FAILED_LOGINS:
            await update_login_failures(db, user["id"], 0, to_text(now + LOCK_DURATION))
        else:
            await update_login_failures(
                db, user["id"], failed_count, user["locked_until"]
            )
        raise LoginFailedError
    if user["failed_login_count"] > 0:
        await update_login_failures(db, user["id"], 0, user["locked_until"])
    return user


async def create_session(db, user_id, now):
    """ログインの印を作って台帳に書き、印そのものを返す（台帳にはハッシュだけ）"""
    await delete_expired_sessions(db, to_text(now))
    token = secrets.token_urlsafe(32)
    await add_session(
        db,
        hash_token(token),
        user_id,
        to_text(now),
        to_text(now + SESSION_LIFETIME),
    )
    return token


async def check_session(db, token, now):
    """ログインの印を確かめて、台帳の行（user_id・expires_at）を返す。だめなら NotLoggedInError"""
    if not token:
        raise NotLoggedInError
    session = await find_session(db, hash_token(token))
    if session is None:
        raise NotLoggedInError
    if datetime.fromisoformat(session["expires_at"]) <= now:
        raise NotLoggedInError
    return session


async def extend_session_if_due(db, token, session, now):
    """前に延ばしてから 1 日たっていたら、期限を今から 30 日後に延ばす。延ばしたら True"""
    expires_at = datetime.fromisoformat(session["expires_at"])
    if now + SESSION_LIFETIME - expires_at < EXTEND_INTERVAL:
        return False
    await extend_session(db, hash_token(token), to_text(now + SESSION_LIFETIME))
    return True


async def logout(db, token):
    """ログインの印の控えを台帳から消す。札がない・台帳にないときは何もしない"""
    if not token:
        return
    await delete_session(db, hash_token(token))
