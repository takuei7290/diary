"""auth.py: ログインのルール。"""

import re
from datetime import datetime, timedelta

import pytest

from diary import passwords
from diary.auth import (
    DUMMY_HASH,
    EXTEND_INTERVAL,
    LOCK_DURATION,
    MAX_FAILED_LOGINS,
    SESSION_LIFETIME,
    authenticate,
    check_session,
    create_session,
    extend_session_if_due,
    hash_token,
    logout,
)
from diary.clock import JST, to_text
from diary.db import add_session, find_user_by_login_name
from diary.errors import LoginFailedError, NotLoggedInError

PEPPER = "test-pepper"
NOW = datetime(2026, 12, 14, 9, 0, tzinfo=JST)
PASSWORD = "Password1"
DUMMY_SALT = bytes(passwords.SALT_BYTES)
ADD_USER = (
    "INSERT INTO users (login_name, display_name, password_hash, locked_until)"
    " VALUES (?, ?, ?, ?)"
)


async def add_user(db, login_name="hanako", locked_until=NOW - timedelta(days=1)):
    """本物のハッシュ（パスワードは PASSWORD）で、ユーザーを 1 人作る。"""
    password_hash = await passwords.hash_password(PASSWORD, PEPPER, passwords.pbkdf2)
    result = await db.run(
        ADD_USER, (login_name, "花子", password_hash, to_text(locked_until))
    )
    return result["last_row_id"]


async def fail_login(db, times, now=NOW):
    """まちがったパスワードで times 回ログインする。"""
    for _ in range(times):
        with pytest.raises(LoginFailedError):
            await authenticate(db, "hanako", "Wrong1234", PEPPER, passwords.pbkdf2, now)


class SpyPbkdf2:
    """手元版の PBKDF2 を呼びつつ、何回・どのソルトと回数で呼ばれたかを覚えておく。"""

    def __init__(self):
        self.calls = []

    async def __call__(self, password, salt, iterations):
        self.calls.append((salt, iterations))
        return await passwords.pbkdf2(password, salt, iterations)


async def test_dummy_hash_has_the_same_cost_as_real_hashes():
    iterations, salt, digest = passwords.parse_hash(DUMMY_HASH)

    assert iterations == passwords.ITERATIONS
    assert len(salt) == passwords.SALT_BYTES
    assert len(digest) == passwords.DIGEST_BYTES


async def test_authenticate_fails_when_user_is_missing(db):
    with pytest.raises(LoginFailedError):
        await authenticate(db, "nobody", "Password1", PEPPER, passwords.pbkdf2, NOW)


async def test_authenticate_computes_dummy_hash_once_when_user_is_missing(db):
    # 時間をそろえるため、いない人でも本物と同じ回数の計算を 1 回する
    spy = SpyPbkdf2()

    with pytest.raises(LoginFailedError):
        await authenticate(db, "nobody", "Password1", PEPPER, spy, NOW)

    assert spy.calls == [(bytes(passwords.SALT_BYTES), passwords.ITERATIONS)]


async def test_authenticate_fails_while_locked_even_with_right_password(db):
    await add_user(db, locked_until=NOW + timedelta(minutes=5))

    with pytest.raises(LoginFailedError):
        await authenticate(db, "hanako", PASSWORD, PEPPER, passwords.pbkdf2, NOW)


async def test_authenticate_computes_only_dummy_hash_while_locked(db):
    # 待たせ中は本物のパスワードを確かめない（合っても通さないので）。時間だけそろえる
    await add_user(db, locked_until=NOW + timedelta(minutes=5))
    spy = SpyPbkdf2()

    with pytest.raises(LoginFailedError):
        await authenticate(db, "hanako", PASSWORD, PEPPER, spy, NOW)

    assert spy.calls == [(DUMMY_SALT, passwords.ITERATIONS)]


async def test_authenticate_is_locked_one_second_before_locked_until(db):
    await add_user(db, locked_until=NOW + timedelta(seconds=1))
    spy = SpyPbkdf2()

    with pytest.raises(LoginFailedError):
        await authenticate(db, "hanako", PASSWORD, PEPPER, spy, NOW)

    assert spy.calls == [(DUMMY_SALT, passwords.ITERATIONS)]


async def test_authenticate_is_not_locked_at_locked_until(db):
    # 「今より後」なら待たせる。ちょうど同じなら、もう待たせない
    user_id = await add_user(db, locked_until=NOW)

    user = await authenticate(db, "hanako", PASSWORD, PEPPER, passwords.pbkdf2, NOW)

    assert user["id"] == user_id


async def test_authenticate_fails_with_wrong_password(db):
    await add_user(db)

    with pytest.raises(LoginFailedError):
        await authenticate(db, "hanako", "Wrong1234", PEPPER, passwords.pbkdf2, NOW)


async def test_authenticate_counts_up_failures_with_wrong_password(db):
    locked_until = NOW - timedelta(days=1)
    await add_user(db, locked_until=locked_until)

    for _ in range(2):
        with pytest.raises(LoginFailedError):
            await authenticate(db, "hanako", "Wrong1234", PEPPER, passwords.pbkdf2, NOW)

    user = await find_user_by_login_name(db, "hanako")
    assert user["failed_login_count"] == 2
    assert user["locked_until"] == to_text(locked_until)


async def test_authenticate_checks_real_hash_with_wrong_password(db):
    # 本物のハッシュ（その人のソルト）で確かめているか
    await add_user(db)
    user = await find_user_by_login_name(db, "hanako")
    _, salt, _ = passwords.parse_hash(user["password_hash"])
    spy = SpyPbkdf2()

    with pytest.raises(LoginFailedError):
        await authenticate(db, "hanako", "Wrong1234", PEPPER, spy, NOW)

    assert spy.calls == [(salt, passwords.ITERATIONS)]


async def test_authenticate_does_not_lock_before_max_failures(db):
    locked_until = NOW - timedelta(days=1)
    await add_user(db, locked_until=locked_until)

    await fail_login(db, MAX_FAILED_LOGINS - 1)

    user = await find_user_by_login_name(db, "hanako")
    assert user["failed_login_count"] == MAX_FAILED_LOGINS - 1
    assert user["locked_until"] == to_text(locked_until)


async def test_authenticate_locks_and_resets_count_at_max_failures(db):
    await add_user(db)

    await fail_login(db, MAX_FAILED_LOGINS)

    user = await find_user_by_login_name(db, "hanako")
    assert user["failed_login_count"] == 0
    assert user["locked_until"] == to_text(NOW + LOCK_DURATION)


async def test_authenticate_rejects_right_password_right_after_lock(db):
    await add_user(db)
    await fail_login(db, MAX_FAILED_LOGINS)

    with pytest.raises(LoginFailedError):
        await authenticate(db, "hanako", PASSWORD, PEPPER, passwords.pbkdf2, NOW)


async def test_authenticate_does_not_lock_again_after_one_miss_when_lock_ends(db):
    # 15 分たったあと 1 回まちがえても、すぐにはまた待たせない
    await add_user(db)
    await fail_login(db, MAX_FAILED_LOGINS)
    after_lock = NOW + LOCK_DURATION

    await fail_login(db, 1, now=after_lock)

    user = await find_user_by_login_name(db, "hanako")
    assert user["failed_login_count"] == 1
    assert user["locked_until"] == to_text(after_lock)


async def test_authenticate_returns_user_with_right_password(db):
    user_id = await add_user(db)

    user = await authenticate(db, "hanako", PASSWORD, PEPPER, passwords.pbkdf2, NOW)

    assert user["id"] == user_id
    assert user["display_name"] == "花子"


async def test_authenticate_accepts_login_name_in_capitals(db):
    # iPhone で先頭が大文字になっても通す。アカウントは小文字でしか作れない
    user_id = await add_user(db)

    user = await authenticate(db, "Hanako", PASSWORD, PEPPER, passwords.pbkdf2, NOW)

    assert user["id"] == user_id


async def test_authenticate_resets_failures_with_right_password(db):
    locked_until = NOW - timedelta(days=1)
    await add_user(db, locked_until=locked_until)
    await fail_login(db, MAX_FAILED_LOGINS - 1)

    await authenticate(db, "hanako", PASSWORD, PEPPER, passwords.pbkdf2, NOW)

    user = await find_user_by_login_name(db, "hanako")
    assert user["failed_login_count"] == 0
    assert user["locked_until"] == to_text(locked_until)


async def test_authenticate_does_not_write_when_failures_are_zero(db):
    # ほとんどのログインは 1 回で合う。0 を 0 に書きなおして D1 への書きこみを増やさない
    await add_user(db)
    written = []
    original_run = db.run

    async def recording_run(sql, params=()):
        written.append(sql)
        return await original_run(sql, params)

    db.run = recording_run

    await authenticate(db, "hanako", PASSWORD, PEPPER, passwords.pbkdf2, NOW)

    assert written == []


async def test_authenticate_accepts_right_password_when_lock_ends(db):
    user_id = await add_user(db)
    await fail_login(db, MAX_FAILED_LOGINS)

    user = await authenticate(
        db, "hanako", PASSWORD, PEPPER, passwords.pbkdf2, NOW + LOCK_DURATION
    )

    assert user["id"] == user_id


def test_hash_token_matches_known_sha256():
    # SHA-256 の決まった答え（"abc" のテストベクトル）
    assert (
        hash_token("abc")
        == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


def test_hash_token_gives_same_hash_for_same_token():
    # 書くときと探すときで同じハッシュにならないと、ログインした直後に切れる
    assert hash_token("same-token") == hash_token("same-token")


def test_hash_token_gives_different_hash_for_different_token():
    assert hash_token("token-a") != hash_token("token-b")


async def all_sessions(db):
    return await db.all("SELECT * FROM sessions ORDER BY created_at, token_hash")


async def test_create_session_stores_hash_and_returns_token(db):
    user_id = await add_user(db)

    token = await create_session(db, user_id, NOW)

    assert await all_sessions(db) == [
        {
            "token_hash": hash_token(token),
            "user_id": user_id,
            "created_at": to_text(NOW),
            "expires_at": to_text(NOW + SESSION_LIFETIME),
        }
    ]


async def test_create_session_does_not_store_raw_token(db):
    # 台帳を見られても、その札でログインされないように
    user_id = await add_user(db)

    token = await create_session(db, user_id, NOW)

    assert all(row["token_hash"] != token for row in await all_sessions(db))


async def test_create_session_token_is_long_and_cookie_safe(db):
    # 32 バイトの乱数を、Cookie にそのまま入れられる文字（英数字と - _）にしたもの
    user_id = await add_user(db)

    token = await create_session(db, user_id, NOW)

    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", token)


async def test_create_session_makes_new_token_every_time(db):
    # PC と iPhone でログインしたら、別々の札になる
    user_id = await add_user(db)

    first = await create_session(db, user_id, NOW)
    second = await create_session(db, user_id, NOW)

    assert first != second
    assert len(await all_sessions(db)) == 2


async def test_create_session_removes_expired_sessions_first(db):
    hanako_id = await add_user(db, "hanako")
    taro_id = await add_user(db, "taro")
    long_ago = to_text(NOW - SESSION_LIFETIME)
    await add_session(db, "a" * 64, taro_id, long_ago, to_text(NOW))
    await add_session(db, "b" * 64, taro_id, long_ago, to_text(NOW + timedelta(days=1)))

    token = await create_session(db, hanako_id, NOW)

    assert [row["token_hash"] for row in await all_sessions(db)] == [
        "b" * 64,
        hash_token(token),
    ]


async def test_check_session_returns_row_for_valid_token(db):
    user_id = await add_user(db)
    token = await create_session(db, user_id, NOW)

    session = await check_session(db, token, NOW + timedelta(days=1))

    assert session == {
        "user_id": user_id,
        "expires_at": to_text(NOW + SESSION_LIFETIME),
    }


@pytest.mark.parametrize("token", [None, ""], ids=["no-cookie", "empty"])
async def test_check_session_rejects_missing_token(db, token):
    with pytest.raises(NotLoggedInError):
        await check_session(db, token, NOW)


async def test_check_session_rejects_unknown_token(db):
    user_id = await add_user(db)
    await create_session(db, user_id, NOW)

    with pytest.raises(NotLoggedInError):
        await check_session(db, "made-up-token", NOW)


async def test_check_session_rejects_token_hash_itself(db):
    # 台帳の控え（ハッシュ）を盗んで Cookie に入れても、ログインできない
    user_id = await add_user(db)
    token = await create_session(db, user_id, NOW)

    with pytest.raises(NotLoggedInError):
        await check_session(db, hash_token(token), NOW)


async def test_check_session_accepts_one_second_before_expiry(db):
    user_id = await add_user(db)
    token = await create_session(db, user_id, NOW)
    just_before = NOW + SESSION_LIFETIME - timedelta(seconds=1)

    session = await check_session(db, token, just_before)

    assert session["user_id"] == user_id


async def test_check_session_rejects_at_expiry(db):
    # 期限ちょうどで使えなくなる（delete_expired_sessions と同じ境目）
    user_id = await add_user(db)
    token = await create_session(db, user_id, NOW)

    with pytest.raises(NotLoggedInError):
        await check_session(db, token, NOW + SESSION_LIFETIME)


async def login_and_check(db, checked_at):
    """NOW にログインして、checked_at に画面を開いたところ。札と台帳の行を返す。"""
    user_id = await add_user(db)
    token = await create_session(db, user_id, NOW)
    session = await check_session(db, token, checked_at)
    return token, session


async def test_extend_session_if_due_waits_until_one_day_passes(db):
    checked_at = NOW + EXTEND_INTERVAL - timedelta(seconds=1)
    token, session = await login_and_check(db, checked_at)

    extended = await extend_session_if_due(db, token, session, checked_at)

    assert extended is False
    assert (await check_session(db, token, checked_at))["expires_at"] == to_text(
        NOW + SESSION_LIFETIME
    )


async def test_extend_session_if_due_extends_when_one_day_passes(db):
    checked_at = NOW + EXTEND_INTERVAL
    token, session = await login_and_check(db, checked_at)

    extended = await extend_session_if_due(db, token, session, checked_at)

    assert extended is True
    assert (await check_session(db, token, checked_at))["expires_at"] == to_text(
        checked_at + SESSION_LIFETIME
    )


async def test_extend_session_if_due_counts_from_now_not_old_expiry(db):
    # 6 日ぶりに開いたら、期限は「今から 30 日後」（前の期限 + 30 日ではない）
    checked_at = NOW + timedelta(days=6, hours=1)
    token, session = await login_and_check(db, checked_at)

    await extend_session_if_due(db, token, session, checked_at)

    assert (await check_session(db, token, checked_at))["expires_at"] == to_text(
        checked_at + SESSION_LIFETIME
    )


async def test_extend_session_if_due_keeps_login_beyond_first_expiry(db):
    # 毎日使っていれば、最初の期限（30 日後）をこえてもログインしたまま
    user_id = await add_user(db)
    token = await create_session(db, user_id, NOW)

    for day in range(1, 40):
        today = NOW + timedelta(days=day)
        session = await check_session(db, token, today)
        await extend_session_if_due(db, token, session, today)

    assert (await check_session(db, token, NOW + timedelta(days=40)))[
        "user_id"
    ] == user_id


async def test_extend_session_if_due_extends_only_that_token(db):
    # PC で開いて延ばしても、iPhone の札の期限は変わらない
    user_id = await add_user(db)
    pc = await create_session(db, user_id, NOW)
    iphone = await create_session(db, user_id, NOW)
    checked_at = NOW + EXTEND_INTERVAL
    session = await check_session(db, pc, checked_at)

    await extend_session_if_due(db, pc, session, checked_at)

    assert (await check_session(db, iphone, checked_at))["expires_at"] == to_text(
        NOW + SESSION_LIFETIME
    )


async def test_logout_makes_token_unusable(db):
    user_id = await add_user(db)
    token = await create_session(db, user_id, NOW)

    await logout(db, token)

    with pytest.raises(NotLoggedInError):
        await check_session(db, token, NOW)


async def test_logout_keeps_other_tokens(db):
    # PC でログアウトしても、iPhone はログインしたまま
    user_id = await add_user(db)
    pc = await create_session(db, user_id, NOW)
    iphone = await create_session(db, user_id, NOW)

    await logout(db, pc)

    assert (await check_session(db, iphone, NOW))["user_id"] == user_id


@pytest.mark.parametrize(
    "token", [None, "", "made-up-token"], ids=["no-cookie", "empty", "unknown"]
)
async def test_logout_does_nothing_without_valid_token(db, token):
    # もうログアウトしている人がもう一度押しても、エラーにしない
    user_id = await add_user(db)
    kept = await create_session(db, user_id, NOW)

    await logout(db, token)

    assert (await check_session(db, kept, NOW))["user_id"] == user_id
