"""db.py: SQL を書いた関数が、思ったとおりに読み書きするか。"""

import sqlite3
from datetime import datetime

import pytest

from diary.clock import JST
from diary.db import (
    add_session,
    delete_expired_sessions,
    delete_session,
    extend_session,
    find_session,
    find_user_by_login_name,
    update_login_failures,
)
from diary.errors import DuplicateError

LOCKED_UNTIL = "2026-12-07T08:00:00+09:00"
LATER = "2026-12-13T23:15:00+09:00"
EXPIRES = "2027-01-12T23:00:00+09:00"
EXTENDED = "2027-01-13T23:00:00+09:00"
TOKEN_HASH = "a" * 64
ADD_USER = (
    "INSERT INTO users (login_name, display_name, password_hash, locked_until)"
    " VALUES (?, ?, ?, ?)"
)


async def add_user(db, login_name, display_name="花子", password_hash="hash"):
    result = await db.run(
        ADD_USER, (login_name, display_name, password_hash, LOCKED_UNTIL)
    )
    return result["last_row_id"]


async def test_find_user_returns_columns_for_login(db):
    user_id = await add_user(db, "hanako", "花子", "pbkdf2_sha256$1$aa$bb")

    user = await find_user_by_login_name(db, "hanako")

    assert user == {
        "id": user_id,
        "display_name": "花子",
        "password_hash": "pbkdf2_sha256$1$aa$bb",
        "failed_login_count": 0,
        "locked_until": LOCKED_UNTIL,
    }


async def test_find_user_picks_the_matching_user(db):
    await add_user(db, "hanako", "花子")
    taro_id = await add_user(db, "taro", "太郎")

    user = await find_user_by_login_name(db, "taro")

    assert user["id"] == taro_id
    assert user["display_name"] == "太郎"


async def test_find_user_returns_none_when_missing(db):
    await add_user(db, "hanako")

    assert await find_user_by_login_name(db, "taro") is None


async def test_find_user_does_not_ignore_case(db):
    await add_user(db, "hanako")

    assert await find_user_by_login_name(db, "Hanako") is None


async def test_find_user_treats_quote_as_plain_text(db):
    await add_user(db, "hanako")

    assert await find_user_by_login_name(db, "' OR '1'='1") is None


async def test_update_login_failures_writes_both_columns(db):
    user_id = await add_user(db, "hanako")

    await update_login_failures(db, user_id, 3, LATER)

    user = await find_user_by_login_name(db, "hanako")
    assert user["failed_login_count"] == 3
    assert user["locked_until"] == LATER


async def test_update_login_failures_can_reset_count(db):
    user_id = await add_user(db, "hanako")
    await update_login_failures(db, user_id, 4, LOCKED_UNTIL)

    await update_login_failures(db, user_id, 0, LOCKED_UNTIL)

    user = await find_user_by_login_name(db, "hanako")
    assert user["failed_login_count"] == 0
    assert user["locked_until"] == LOCKED_UNTIL


async def test_update_login_failures_leaves_other_users_alone(db):
    hanako_id = await add_user(db, "hanako")
    await add_user(db, "taro")

    await update_login_failures(db, hanako_id, 3, LATER)

    taro = await find_user_by_login_name(db, "taro")
    assert taro["failed_login_count"] == 0
    assert taro["locked_until"] == LOCKED_UNTIL


# sqlite3 は datetime をそのまま渡すと、警告だけ出して空白区切りの文字で入れようとする
# （design.md のデータ型）。止めるのは表の CHECK
@pytest.mark.filterwarnings("ignore:The default datetime adapter:DeprecationWarning")
async def test_update_login_failures_rejects_datetime_not_made_text(db):
    user_id = await add_user(db, "hanako")
    not_text = datetime(2026, 12, 13, 23, 15, tzinfo=JST)

    with pytest.raises(sqlite3.IntegrityError):
        await update_login_failures(db, user_id, 0, not_text)


async def all_sessions(db):
    return await db.all("SELECT * FROM sessions ORDER BY token_hash")


async def test_add_session_writes_all_columns(db):
    user_id = await add_user(db, "hanako")

    await add_session(db, TOKEN_HASH, user_id, LATER, EXPIRES)

    assert await all_sessions(db) == [
        {
            "token_hash": TOKEN_HASH,
            "user_id": user_id,
            "created_at": LATER,
            "expires_at": EXPIRES,
        }
    ]


async def test_add_session_allows_many_per_user(db):
    user_id = await add_user(db, "hanako")

    await add_session(db, "a" * 64, user_id, LATER, EXPIRES)
    await add_session(db, "b" * 64, user_id, LATER, EXPIRES)

    assert [row["token_hash"] for row in await all_sessions(db)] == [
        "a" * 64,
        "b" * 64,
    ]


async def test_add_session_rejects_same_token_hash(db):
    user_id = await add_user(db, "hanako")
    await add_session(db, TOKEN_HASH, user_id, LATER, EXPIRES)

    with pytest.raises(DuplicateError):
        await add_session(db, TOKEN_HASH, user_id, LATER, EXPIRES)


async def test_add_session_rejects_unknown_user(db):
    with pytest.raises(sqlite3.IntegrityError):
        await add_session(db, TOKEN_HASH, 999, LATER, EXPIRES)


async def test_find_session_returns_user_and_expiry(db):
    user_id = await add_user(db, "hanako")
    await add_session(db, TOKEN_HASH, user_id, LATER, EXPIRES)

    session = await find_session(db, TOKEN_HASH)

    assert session == {"user_id": user_id, "expires_at": EXPIRES}


async def test_find_session_picks_the_matching_token(db):
    hanako_id = await add_user(db, "hanako")
    taro_id = await add_user(db, "taro")
    await add_session(db, "a" * 64, hanako_id, LATER, EXPIRES)
    await add_session(db, "b" * 64, taro_id, LATER, EXPIRES)

    session = await find_session(db, "b" * 64)

    assert session["user_id"] == taro_id


async def test_find_session_returns_none_when_missing(db):
    user_id = await add_user(db, "hanako")
    await add_session(db, "a" * 64, user_id, LATER, EXPIRES)

    assert await find_session(db, "b" * 64) is None


async def test_find_session_returns_expired_row_too(db):
    # 期限が過ぎたかを決めるのは auth.py。db.py は行をそのまま返す
    user_id = await add_user(db, "hanako")
    await add_session(db, TOKEN_HASH, user_id, LOCKED_UNTIL, LOCKED_UNTIL)

    session = await find_session(db, TOKEN_HASH)

    assert session["expires_at"] == LOCKED_UNTIL


async def test_extend_session_writes_new_expiry(db):
    user_id = await add_user(db, "hanako")
    await add_session(db, TOKEN_HASH, user_id, LATER, EXPIRES)

    await extend_session(db, TOKEN_HASH, EXTENDED)

    assert await all_sessions(db) == [
        {
            "token_hash": TOKEN_HASH,
            "user_id": user_id,
            "created_at": LATER,
            "expires_at": EXTENDED,
        }
    ]


async def test_extend_session_leaves_other_sessions_alone(db):
    # 同じ人の PC と iPhone の印。延ばすのは使った 1 つだけ
    user_id = await add_user(db, "hanako")
    await add_session(db, "a" * 64, user_id, LATER, EXPIRES)
    await add_session(db, "b" * 64, user_id, LATER, EXPIRES)

    await extend_session(db, "a" * 64, EXTENDED)

    assert await find_session(db, "b" * 64) == {
        "user_id": user_id,
        "expires_at": EXPIRES,
    }


async def test_delete_session_removes_the_row(db):
    user_id = await add_user(db, "hanako")
    await add_session(db, TOKEN_HASH, user_id, LATER, EXPIRES)

    await delete_session(db, TOKEN_HASH)

    assert await all_sessions(db) == []


async def test_delete_session_leaves_other_sessions_alone(db):
    # PC でログアウトしても、iPhone はログインしたまま
    user_id = await add_user(db, "hanako")
    await add_session(db, "a" * 64, user_id, LATER, EXPIRES)
    await add_session(db, "b" * 64, user_id, LATER, EXPIRES)

    await delete_session(db, "a" * 64)

    assert [row["token_hash"] for row in await all_sessions(db)] == ["b" * 64]


async def test_delete_session_does_nothing_when_missing(db):
    user_id = await add_user(db, "hanako")
    await add_session(db, "a" * 64, user_id, LATER, EXPIRES)

    await delete_session(db, "b" * 64)

    assert [row["token_hash"] for row in await all_sessions(db)] == ["a" * 64]


async def test_delete_expired_sessions_uses_now_as_the_border(db):
    # 前・ちょうど・後。ちょうどの行も期限切れとして消す
    now = "2026-12-14T09:00:00+09:00"
    user_id = await add_user(db, "hanako")
    await add_session(db, "a" * 64, user_id, LATER, "2026-12-14T08:59:59+09:00")
    await add_session(db, "b" * 64, user_id, LATER, now)
    await add_session(db, "c" * 64, user_id, LATER, "2026-12-14T09:00:01+09:00")

    await delete_expired_sessions(db, now)

    assert [row["token_hash"] for row in await all_sessions(db)] == ["c" * 64]


async def test_delete_expired_sessions_removes_every_users_rows(db):
    hanako_id = await add_user(db, "hanako")
    taro_id = await add_user(db, "taro")
    await add_session(db, "a" * 64, hanako_id, LOCKED_UNTIL, LOCKED_UNTIL)
    await add_session(db, "b" * 64, taro_id, LOCKED_UNTIL, LOCKED_UNTIL)
    await add_session(db, "c" * 64, taro_id, LATER, EXPIRES)

    await delete_expired_sessions(db, LATER)

    assert [row["token_hash"] for row in await all_sessions(db)] == ["c" * 64]


async def test_delete_expired_sessions_compares_across_month_and_year(db):
    # 文字の辞書順が時刻の順と同じになっているか（月・年をまたぐ）
    user_id = await add_user(db, "hanako")
    await add_session(db, "a" * 64, user_id, LATER, "2026-09-30T23:59:59+09:00")
    await add_session(db, "b" * 64, user_id, LATER, "2027-01-01T00:00:00+09:00")

    await delete_expired_sessions(db, "2026-10-01T00:00:00+09:00")

    assert [row["token_hash"] for row in await all_sessions(db)] == ["b" * 64]
