from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Annotated

import pytest
from fastapi import Depends, FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.testclient import TestClient

from diary import auth
from diary.app import (
    add_security_headers,
    app,
    extend_session_cookie,
    redirect_to_login,
    reject_cross_site_requests,
)
from diary.clock import JST
from diary.deps import LOGIN_URL, get_current_user, get_db, get_now
from diary.errors import NotLoggedInError


def with_env(asgi_app, **values):
    """Workers の env の代わりに、決めた値を request.scope["env"] に入れる。"""
    env = SimpleNamespace(**values)

    async def wrapped(scope, receive, send):
        scope["env"] = env
        await asgi_app(scope, receive, send)

    return wrapped


def test_response_has_security_headers():
    client = TestClient(app, base_url="https://testserver")

    # ログインのいらない画面で見る（/ はログイン必須でデータベースが要る）
    response = client.get("/login")

    assert response.status_code == 200
    assert "content-security-policy" in response.headers
    assert "x-content-type-options" in response.headers
    assert "referrer-policy" in response.headers
    assert "strict-transport-security" in response.headers


def test_development_omits_hsts():
    client = TestClient(
        with_env(app, APP_ENV="development"), base_url="https://testserver"
    )

    response = client.get("/login")

    assert response.status_code == 200

    assert "strict-transport-security" not in response.headers
    assert "content-security-policy" in response.headers


LOGIN_AT = datetime(2026, 12, 14, 9, 0, tzinfo=JST)
ADD_USER = (
    "INSERT INTO users (login_name, display_name, password_hash, locked_until)"
    " VALUES ('hanako', '花子', 'hash', '2026-12-01T00:00:00+09:00')"
)


def session_app(db, now):
    """extend_session_cookie だけを付けた、ログインが必要な URL を持つアプリ。"""
    test_app = FastAPI()
    test_app.middleware("http")(extend_session_cookie)
    test_app.middleware("http")(add_security_headers)
    test_app.add_exception_handler(NotLoggedInError, redirect_to_login)

    @test_app.get("/json")
    async def json_page(user_id: Annotated[int, Depends(get_current_user)]):
        return {"user_id": user_id}

    @test_app.get("/html", response_class=HTMLResponse)
    async def html_page(user_id: Annotated[int, Depends(get_current_user)]):
        return "<p>日記</p>"

    @test_app.get("/redirect")
    async def redirect_page(user_id: Annotated[int, Depends(get_current_user)]):
        return RedirectResponse("/html", status_code=303)

    @test_app.post("/save")
    async def save(user_id: Annotated[int, Depends(get_current_user)]):
        return {"saved": True}

    @test_app.get("/public")
    async def public_page():
        return {"ok": True}

    test_app.dependency_overrides[get_db] = lambda: db
    test_app.dependency_overrides[get_now] = lambda: now
    return test_app


async def logged_in_token(db):
    result = await db.run(ADD_USER)
    return await auth.create_session(db, result["last_row_id"], LOGIN_AT)


def get_with_token(test_app, path, token):
    client = TestClient(test_app, base_url="https://testserver")
    return client.get(
        path, headers={"Cookie": f"session={token}"}, follow_redirects=False
    )


def test_app_has_extend_session_cookie_middleware():
    dispatches = [m.kwargs.get("dispatch") for m in app.user_middleware]

    assert extend_session_cookie in dispatches


@pytest.mark.parametrize("path", ["/json", "/html", "/redirect"])
async def test_extended_request_gets_same_token_cookie_for_30_days(db, path):
    token = await logged_in_token(db)
    next_day = LOGIN_AT + timedelta(days=1)

    response = get_with_token(session_app(db, next_day), path, token)

    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"session={token};")
    assert "Max-Age=2592000" in cookie
    assert "HttpOnly" in cookie
    assert "Secure" in cookie
    assert "SameSite=lax" in cookie


async def test_not_extended_request_gets_no_cookie(db):
    token = await logged_in_token(db)
    same_day = LOGIN_AT + timedelta(hours=1)

    response = get_with_token(session_app(db, same_day), "/json", token)

    assert response.status_code == 200
    assert "set-cookie" not in response.headers


async def test_page_without_login_check_gets_no_cookie(db):
    token = await logged_in_token(db)
    next_day = LOGIN_AT + timedelta(days=1)

    response = get_with_token(session_app(db, next_day), "/public", token)

    assert response.status_code == 200
    assert "set-cookie" not in response.headers


def test_login_url_is_login():
    assert LOGIN_URL == "/login"


def test_app_has_redirect_to_login_handler():
    assert app.exception_handlers[NotLoggedInError] is redirect_to_login


def test_not_logged_in_is_sent_to_login_page(db):
    client = TestClient(session_app(db, LOGIN_AT), base_url="https://testserver")

    response = client.get("/html", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/login"
    assert "set-cookie" not in response.headers


def test_not_logged_in_post_is_sent_to_login_page_as_get(db):
    client = TestClient(session_app(db, LOGIN_AT), base_url="https://testserver")

    response = client.post("/save", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/login"


async def test_expired_session_is_sent_to_login_page(db):
    token = await logged_in_token(db)
    expired = LOGIN_AT + auth.SESSION_LIFETIME

    response = get_with_token(session_app(db, expired), "/html", token)

    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_redirect_to_login_has_security_headers(db):
    client = TestClient(session_app(db, LOGIN_AT), base_url="https://testserver")

    response = client.get("/html", follow_redirects=False)

    assert response.status_code == 303
    assert "content-security-policy" in response.headers
    assert "strict-transport-security" in response.headers


def csrf_app():
    """reject_cross_site_requests だけを付けた、データを変える URL を持つアプリ。"""
    test_app = FastAPI()
    test_app.middleware("http")(reject_cross_site_requests)
    test_app.state.ran = []

    @test_app.api_route("/change", methods=["GET", "HEAD", "POST", "PUT", "DELETE"])
    async def change(request: Request):
        test_app.state.ran.append(request.method)
        return {"ok": True}

    return test_app


def send(test_app, method, headers):
    client = TestClient(test_app, base_url="https://testserver")
    return client.request(method, "/change", headers=headers)


@pytest.mark.parametrize("method", ["GET", "HEAD"])
def test_csrf_lets_safe_methods_through_even_from_other_site(method):
    test_app = csrf_app()

    response = send(test_app, method, {"Sec-Fetch-Site": "cross-site"})

    assert response.status_code == 200
    assert test_app.state.ran == [method]


@pytest.mark.parametrize("fetch_site", ["same-origin", "none"])
def test_csrf_lets_post_from_own_site_or_user_through(fetch_site):
    test_app = csrf_app()

    response = send(test_app, "POST", {"Sec-Fetch-Site": fetch_site})

    assert response.status_code == 200
    assert test_app.state.ran == ["POST"]


@pytest.mark.parametrize("fetch_site", ["same-site", "cross-site", "unknown"])
def test_csrf_rejects_post_from_other_site(fetch_site):
    test_app = csrf_app()

    response = send(test_app, "POST", {"Sec-Fetch-Site": fetch_site})

    assert response.status_code == 403
    assert response.text == "よそのサイトからの送信は受け付けていません"
    assert test_app.state.ran == []


@pytest.mark.parametrize("method", ["PUT", "DELETE"])
def test_csrf_checks_other_changing_methods_too(method):
    test_app = csrf_app()

    response = send(test_app, method, {"Sec-Fetch-Site": "cross-site"})

    assert response.status_code == 403
    assert test_app.state.ran == []


def test_csrf_without_fetch_site_lets_own_origin_through():
    test_app = csrf_app()

    response = send(test_app, "POST", {"Origin": "https://testserver"})

    assert response.status_code == 200
    assert test_app.state.ran == ["POST"]


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.workers.dev"},
        {"Origin": "http://testserver"},
        {"Origin": "https://testserver.evil.dev"},
        {"Origin": "null"},
        {},
    ],
    ids=["よそ", "http", "後ろに足した", "null", "ヘッダーなし"],
)
def test_csrf_without_fetch_site_rejects_other_or_missing_origin(headers):
    test_app = csrf_app()

    response = send(test_app, "POST", headers)

    assert response.status_code == 403
    assert test_app.state.ran == []


def test_csrf_trusts_fetch_site_over_origin():
    test_app = csrf_app()

    response = send(
        test_app,
        "POST",
        {"Sec-Fetch-Site": "cross-site", "Origin": "https://testserver"},
    )

    assert response.status_code == 403
    assert test_app.state.ran == []


def test_real_app_rejects_cross_site_post_with_security_headers():
    client = TestClient(app, base_url="https://testserver")

    response = client.post("/", headers={"Sec-Fetch-Site": "cross-site"})

    assert response.status_code == 403
    assert "content-security-policy" in response.headers
    assert "strict-transport-security" in response.headers


def test_real_app_passes_same_origin_post_to_routing():
    client = TestClient(app, base_url="https://testserver")

    response = client.post("/", headers={"Sec-Fetch-Site": "same-origin"})

    # 「/」に POST の URL はないので 405。CSRF の係は通り抜けた
    assert response.status_code == 405
