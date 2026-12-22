import hashlib
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.responses import Response
from fastapi.testclient import TestClient

from diary import auth, clock, passwords
from diary.clock import JST
from diary.deps import (
    SESSION_COOKIE,
    delete_session_cookie,
    get_current_user,
    get_db,
    get_now,
    get_pbkdf2,
    get_pepper,
    set_session_cookie,
)
from diary.errors import NotLoggedInError


class SpyMakeDB:
    """entry.py が棚に置く D1DB の代わり。受け取った D1 を覚えて、包んだ印を返す。"""

    def __init__(self):
        self.calls = []

    def __call__(self, d1):
        self.calls.append(d1)
        return ("包んだ", d1)


def make_request(make_db, env):
    """entry.py と asgi.fetch がしてくれることのまね: 棚に make_db、scope に env。"""
    app = FastAPI()
    app.state.make_db = make_db
    return Request({"type": "http", "app": app, "env": env})


def request_with_state(**state):
    """entry.py が棚（app.state）に物を置いたあとのリクエストのまね。"""
    app = FastAPI()
    for name, value in state.items():
        setattr(app.state, name, value)
    return Request({"type": "http", "app": app})


def request_with_env(env):
    """asgi.fetch が env を入れたあとのリクエストのまね。"""
    return Request({"type": "http", "env": env})


def with_env(app, env):
    """asgi.fetch のまね: リクエストの scope に Workers の env を入れてからアプリに渡す。"""

    async def asgi_app(scope, receive, send):
        scope["env"] = env
        await app(scope, receive, send)

    return asgi_app


async def test_get_db_wraps_env_db_with_make_db():
    spy = SpyMakeDB()
    request = make_request(spy, SimpleNamespace(DB="本物の D1"))

    db = await get_db(request)

    assert db == ("包んだ", "本物の D1")
    assert spy.calls == ["本物の D1"]


async def test_get_db_makes_new_one_for_each_request():
    spy = SpyMakeDB()

    first = await get_db(make_request(spy, SimpleNamespace(DB="D1 その 1")))
    second = await get_db(make_request(spy, SimpleNamespace(DB="D1 その 2")))

    assert first == ("包んだ", "D1 その 1")
    assert second == ("包んだ", "D1 その 2")
    assert spy.calls == ["D1 その 1", "D1 その 2"]


def test_get_db_works_as_fastapi_dependency():
    spy = SpyMakeDB()
    app = FastAPI()
    app.state.make_db = spy

    @app.get("/")
    async def index(db: Annotated[object, Depends(get_db)]):
        return {"db": list(db)}

    client = TestClient(with_env(app, SimpleNamespace(DB="本物の D1")))
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {"db": ["包んだ", "本物の D1"]}


def test_get_db_can_be_replaced_in_tests():
    app = FastAPI()

    @app.get("/")
    async def index(db: Annotated[object, Depends(get_db)]):
        return {"db": db}

    app.dependency_overrides[get_db] = lambda: "テスト用の DB"
    response = TestClient(app).get("/")

    assert response.status_code == 200
    assert response.json() == {"db": "テスト用の DB"}


async def test_get_pbkdf2_returns_function_put_on_app_state():
    request = request_with_state(pbkdf2=passwords.pbkdf2)

    assert await get_pbkdf2(request) is passwords.pbkdf2


async def test_get_pbkdf2_does_not_call_the_function():
    calls = []

    async def spy_pbkdf2(password, salt, iterations):
        calls.append((password, salt, iterations))
        return b"x" * 32

    request = request_with_state(pbkdf2=spy_pbkdf2)

    assert await get_pbkdf2(request) is spy_pbkdf2
    assert calls == []


def test_get_pbkdf2_can_be_used_in_url_function():
    app = FastAPI()
    app.state.pbkdf2 = passwords.pbkdf2

    @app.get("/")
    async def index(pbkdf2_func: Annotated[object, Depends(get_pbkdf2)]):
        digest = await pbkdf2_func("パスワード".encode(), bytes(16), 1000)
        return {"digest": digest.hex()}

    response = TestClient(app).get("/")

    expected = hashlib.pbkdf2_hmac("sha256", "パスワード".encode(), bytes(16), 1000)
    assert response.status_code == 200
    assert response.json() == {"digest": expected.hex()}


async def test_get_pepper_returns_pepper_from_env():
    request = request_with_env(SimpleNamespace(PEPPER="本番の鍵"))

    assert await get_pepper(request) == "本番の鍵"


@pytest.mark.parametrize(
    "env",
    [SimpleNamespace(), SimpleNamespace(PEPPER=""), SimpleNamespace(PEPPER=None)],
    ids=["ない", "空", "None"],
)
async def test_get_pepper_stops_when_missing_or_empty(env):
    with pytest.raises(RuntimeError, match="PEPPER"):
        await get_pepper(request_with_env(env))


def test_get_pepper_missing_makes_500_and_url_function_does_not_run():
    app = FastAPI()
    ran = []

    @app.get("/")
    async def index(pepper: Annotated[str, Depends(get_pepper)]):
        ran.append(pepper)
        return {"ok": True}

    client = TestClient(
        with_env(app, SimpleNamespace(PEPPER="")), raise_server_exceptions=False
    )
    response = client.get("/")

    assert response.status_code == 500
    assert ran == []


async def test_get_now_returns_current_japan_time():
    before = datetime.now(JST)
    now = await get_now()
    after = datetime.now(JST)

    assert before <= now <= after
    assert now.utcoffset() == timedelta(hours=9)


async def test_get_now_uses_clock_now(monkeypatch):
    stopped = datetime(2026, 12, 14, 9, 0, tzinfo=JST)
    monkeypatch.setattr(clock, "now", lambda: stopped)

    assert await get_now() == stopped


def test_get_now_is_same_within_request_and_new_for_next_request(monkeypatch):
    times = iter(
        [
            datetime(2026, 12, 14, 23, 59, 59, tzinfo=JST),
            datetime(2026, 12, 15, 0, 0, 0, tzinfo=JST),
        ]
    )
    monkeypatch.setattr(clock, "now", lambda: next(times))

    async def get_user_checked_at(now: Annotated[datetime, Depends(get_now)]):
        return now

    app = FastAPI()

    @app.get("/")
    async def index(
        checked_at: Annotated[datetime, Depends(get_user_checked_at)],
        now: Annotated[datetime, Depends(get_now)],
    ):
        return {"checked_at": checked_at.isoformat(), "now": now.isoformat()}

    client = TestClient(app)
    first = client.get("/").json()
    second = client.get("/").json()

    assert first == {
        "checked_at": "2026-12-14T23:59:59+09:00",
        "now": "2026-12-14T23:59:59+09:00",
    }
    assert second == {
        "checked_at": "2026-12-15T00:00:00+09:00",
        "now": "2026-12-15T00:00:00+09:00",
    }


LOGIN_AT = datetime(2026, 12, 14, 9, 0, tzinfo=JST)
ADD_USER = (
    "INSERT INTO users (login_name, display_name, password_hash, locked_until)"
    " VALUES (?, ?, 'hash', '2026-12-01T00:00:00+09:00')"
)


async def add_user(db, login_name):
    result = await db.run(ADD_USER, (login_name, login_name))
    return result["last_row_id"]


def user_app(db, now):
    """get_current_user を使う URL を 1 つ持ったアプリ。db と時計は差しかえる。"""
    app = FastAPI()

    @app.get("/me")
    async def me(user_id: Annotated[int, Depends(get_current_user)]):
        return {"user_id": user_id}

    @app.middleware("http")
    async def show_mark(request, call_next):
        # app.py のミドルウェアのまね: deps.py が置いた印を読んで、ヘッダーで見せる
        response = await call_next(request)
        mark = getattr(request.state, "session_extended", False)
        response.headers["x-session-extended"] = str(mark)
        return response

    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_now] = lambda: now
    return app


def get_me(app, cookies=None):
    client = TestClient(app, base_url="https://testserver")
    headers = {}
    if cookies:
        headers["Cookie"] = "; ".join(f"{k}={v}" for k, v in cookies.items())
    return client.get("/me", headers=headers)


def test_session_cookie_name_is_session():
    assert SESSION_COOKIE == "session"


async def test_get_current_user_returns_user_id_of_cookie_owner(db):
    await add_user(db, "taro")
    hanako_id = await add_user(db, "hanako")
    token = await auth.create_session(db, hanako_id, LOGIN_AT)

    response = get_me(user_app(db, LOGIN_AT), {"session": token})

    assert response.status_code == 200
    assert response.json() == {"user_id": hanako_id}


def test_get_current_user_without_cookie_is_not_logged_in(db):
    with pytest.raises(NotLoggedInError):
        get_me(user_app(db, LOGIN_AT))


def test_get_current_user_with_unknown_token_is_not_logged_in(db):
    with pytest.raises(NotLoggedInError):
        get_me(user_app(db, LOGIN_AT), {"session": "unknown-token"})


async def test_get_current_user_reads_only_session_cookie(db):
    user_id = await add_user(db, "hanako")
    token = await auth.create_session(db, user_id, LOGIN_AT)

    with pytest.raises(NotLoggedInError):
        get_me(user_app(db, LOGIN_AT), {"token": token, "Session": token})


async def test_get_current_user_uses_now_from_get_now(db):
    user_id = await add_user(db, "hanako")
    # 1 つ目を開くと期限が延びるので、確かめる札を分ける
    token_a = await auth.create_session(db, user_id, LOGIN_AT)
    token_b = await auth.create_session(db, user_id, LOGIN_AT)
    just_before = LOGIN_AT + auth.SESSION_LIFETIME - timedelta(seconds=1)
    expired = LOGIN_AT + auth.SESSION_LIFETIME

    response = get_me(user_app(db, just_before), {"session": token_a})
    assert response.json() == {"user_id": user_id}

    with pytest.raises(NotLoggedInError):
        get_me(user_app(db, expired), {"session": token_b})


async def expires_at_of(db, token):
    row = await db.first(
        "SELECT expires_at FROM sessions WHERE token_hash = ?",
        (auth.hash_token(token),),
    )
    return row["expires_at"]


async def test_get_current_user_extends_after_one_day_and_leaves_mark(db):
    user_id = await add_user(db, "hanako")
    token = await auth.create_session(db, user_id, LOGIN_AT)
    next_day = LOGIN_AT + timedelta(days=1)

    response = get_me(user_app(db, next_day), {"session": token})

    assert response.json() == {"user_id": user_id}
    assert response.headers["x-session-extended"] == "True"
    assert await expires_at_of(db, token) == "2027-01-14T09:00:00+09:00"


async def test_get_current_user_does_not_extend_within_one_day(db):
    user_id = await add_user(db, "hanako")
    token = await auth.create_session(db, user_id, LOGIN_AT)
    almost_next_day = LOGIN_AT + timedelta(days=1) - timedelta(seconds=1)

    response = get_me(user_app(db, almost_next_day), {"session": token})

    assert response.json() == {"user_id": user_id}
    assert response.headers["x-session-extended"] == "False"
    assert await expires_at_of(db, token) == "2027-01-13T09:00:00+09:00"


async def test_get_current_user_keeps_logged_in_past_first_expiry_when_used(db):
    user_id = await add_user(db, "hanako")
    token = await auth.create_session(db, user_id, LOGIN_AT)

    for day in range(1, 41):
        now = LOGIN_AT + timedelta(days=day)
        response = get_me(user_app(db, now), {"session": token})
        assert response.json() == {"user_id": user_id}


def test_mark_is_not_left_when_not_logged_in(db):
    app = user_app(db, LOGIN_AT)
    client = TestClient(
        app, base_url="https://testserver", raise_server_exceptions=False
    )

    response = client.get("/me")

    assert response.status_code == 500
    assert response.headers.get("x-session-extended") in (None, "False")


def cookie_parts(response):
    """Set-Cookie を「名前=値」と、設定の集まりに分ける（設定の名前は小文字にそろえる）。"""
    first, *attributes = response.headers["set-cookie"].split("; ")
    parts = {}
    for attribute in attributes:
        key, _, value = attribute.partition("=")
        parts[key.lower()] = value
    return first, parts


def test_set_session_cookie_puts_token_with_all_protections():
    response = Response()

    set_session_cookie(response, "abc123")

    first, parts = cookie_parts(response)
    assert first == "session=abc123"
    assert parts == {
        "httponly": "",
        "max-age": "2592000",
        "path": "/",
        "samesite": "lax",
        "secure": "",
    }


def test_set_session_cookie_max_age_matches_session_lifetime():
    response = Response()

    set_session_cookie(response, "abc123")

    _, parts = cookie_parts(response)
    assert int(parts["max-age"]) == auth.SESSION_LIFETIME.total_seconds()
    assert int(parts["max-age"]) == 30 * 24 * 60 * 60


async def test_cookie_set_by_set_session_cookie_is_read_by_get_current_user(db):
    user_id = await add_user(db, "hanako")
    token = await auth.create_session(db, user_id, LOGIN_AT)
    app = user_app(db, LOGIN_AT)

    @app.get("/give")
    async def give():
        response = Response()
        set_session_cookie(response, token)
        return response

    client = TestClient(app, base_url="https://testserver")
    client.get("/give")
    response = client.get("/me")

    assert response.json() == {"user_id": user_id}


def test_delete_session_cookie_expires_it_now_with_same_protections():
    response = Response()

    delete_session_cookie(response)

    first, parts = cookie_parts(response)
    assert first == 'session=""'
    assert parts["max-age"] == "0"
    assert parts["path"] == "/"
    assert parts["samesite"] == "lax"
    assert "httponly" in parts
    assert "secure" in parts


def test_delete_session_cookie_uses_same_settings_as_set_session_cookie():
    set_response = Response()
    delete_response = Response()

    set_session_cookie(set_response, "abc123")
    delete_session_cookie(delete_response)

    _, set_parts = cookie_parts(set_response)
    _, delete_parts = cookie_parts(delete_response)
    for name in ["path", "samesite", "httponly", "secure"]:
        assert delete_parts[name] == set_parts[name]


def test_cookie_is_gone_from_browser_after_delete_session_cookie():
    app = FastAPI()

    @app.get("/give")
    async def give():
        response = Response()
        set_session_cookie(response, "abc123")
        return response

    @app.get("/take")
    async def take():
        response = Response()
        delete_session_cookie(response)
        return response

    client = TestClient(app, base_url="https://testserver")
    client.get("/give")
    assert client.cookies.get(SESSION_COOKIE) == "abc123"

    client.get("/take")
    assert client.cookies.get(SESSION_COOKIE) is None
