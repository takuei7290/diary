import hashlib
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

from diary import clock, passwords
from diary.clock import JST
from diary.deps import get_db, get_now, get_pbkdf2, get_pepper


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
