from types import SimpleNamespace

from fastapi.testclient import TestClient

from diary.app import app


def with_env(asgi_app, **values):
    """Workers の env の代わりに、決めた値を request.scope["env"] に入れる。"""
    env = SimpleNamespace(**values)

    async def wrapped(scope, receive, send):
        scope["env"] = env
        await asgi_app(scope, receive, send)

    return wrapped


def test_response_has_security_headers():
    client = TestClient(app, base_url="https://testserver")

    response = client.get("/")

    assert "content-security-policy" in response.headers
    assert "x-content-type-options" in response.headers
    assert "referrer-policy" in response.headers
    assert "strict-transport-security" in response.headers


def test_development_omits_hsts():
    client = TestClient(
        with_env(app, APP_ENV="development"), base_url="https://testserver"
    )

    response = client.get("/")

    assert "strict-transport-security" not in response.headers
    assert "content-security-policy" in response.headers
