from types import SimpleNamespace
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from fastapi.testclient import TestClient

from diary.deps import get_db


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
