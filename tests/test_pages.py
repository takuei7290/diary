from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from diary import auth, passwords
from diary.app import app
from diary.clock import JST
from diary.deps import get_db, get_now, get_pbkdf2, get_pepper
from diary.pages import LOGIN_FAILED_MESSAGE, TEMPLATES_DIR

PEPPER = "test-pepper"
NOW = datetime(2026, 12, 14, 9, 0, tzinfo=JST)
PASSWORD = "Password1"
ADD_USER = (
    "INSERT INTO users (login_name, display_name, password_hash, locked_until)"
    " VALUES (?, '花子', ?, '2026-12-01T00:00:00+09:00')"
)
# ブラウザが同じサイトのフォームから送ったときに付く消印（CSRF の係を通るため）
SAME_ORIGIN = {"Sec-Fetch-Site": "same-origin"}


def https_client():
    return TestClient(app, base_url="https://testserver")


def test_templates_dir_is_src_templates():
    assert TEMPLATES_DIR.name == "templates"
    assert TEMPLATES_DIR.parent.name == "src"
    assert (TEMPLATES_DIR / "login.html").is_file()


def test_login_page_shows_form():
    response = https_client().get("/login")

    assert response.status_code == 200
    assert response.headers["content-type"] == "text/html; charset=utf-8"
    assert '<form method="post" action="/login">' in response.text
    assert 'name="login_name"' in response.text
    assert 'name="password"' in response.text
    assert 'type="password"' in response.text


def test_login_page_first_time_has_no_error_and_empty_login_name():
    response = https_client().get("/login")

    assert 'role="alert"' not in response.text
    assert 'value=""' in response.text


def test_login_page_stops_iphone_keyboard_changes():
    response = https_client().get("/login")

    assert 'autocapitalize="none"' in response.text
    assert 'autocorrect="off"' in response.text


def test_login_page_does_not_need_login_and_has_security_headers():
    response = https_client().get("/login", follow_redirects=False)

    assert response.status_code == 200
    assert "content-security-policy" in response.headers
    assert "set-cookie" not in response.headers


@pytest.fixture
def login_client(db):
    """道具係をテスト用に差しかえた、本物の app のクライアント。"""
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_pepper] = lambda: PEPPER
    app.dependency_overrides[get_pbkdf2] = lambda: passwords.pbkdf2
    app.dependency_overrides[get_now] = lambda: NOW
    yield TestClient(app, base_url="https://testserver")
    app.dependency_overrides.clear()


async def add_user(db, login_name="hanako"):
    password_hash = await passwords.hash_password(PASSWORD, PEPPER, passwords.pbkdf2)
    result = await db.run(ADD_USER, (login_name, password_hash))
    return result["last_row_id"]


def post_login(client, data):
    return client.post("/login", data=data, headers=SAME_ORIGIN, follow_redirects=False)


def test_login_failed_message_is_same_as_design():
    assert LOGIN_FAILED_MESSAGE == "ログイン名かパスワードがちがいます"


async def test_login_with_wrong_password_shows_message_and_keeps_login_name(
    db, login_client
):
    await add_user(db)

    response = post_login(
        login_client, {"login_name": "hanako", "password": "Wrong1234"}
    )

    assert response.status_code == 200
    assert f'<p role="alert">{LOGIN_FAILED_MESSAGE}</p>' in response.text
    assert 'value="hanako"' in response.text
    assert "Wrong1234" not in response.text
    assert "set-cookie" not in response.headers


async def test_login_with_unknown_user_shows_same_message(db, login_client):
    await add_user(db)

    response = post_login(login_client, {"login_name": "nobody", "password": PASSWORD})

    assert response.status_code == 200
    assert f'<p role="alert">{LOGIN_FAILED_MESSAGE}</p>' in response.text
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize(
    "data",
    [{}, {"login_name": "", "password": ""}, {"login_name": "hanako"}],
    ids=["欄なし", "両方空", "パスワードなし"],
)
async def test_login_with_missing_fields_shows_message_not_422(db, login_client, data):
    await add_user(db)

    response = post_login(login_client, data)

    assert response.status_code == 200
    assert f'<p role="alert">{LOGIN_FAILED_MESSAGE}</p>' in response.text


async def test_login_failure_is_counted(db, login_client):
    await add_user(db)

    post_login(login_client, {"login_name": "hanako", "password": "Wrong1234"})

    row = await db.first(
        "SELECT failed_login_count FROM users WHERE login_name = 'hanako'"
    )
    assert row == {"failed_login_count": 1}


def test_login_name_is_escaped_when_shown_again(login_client):
    response = post_login(
        login_client, {"login_name": '"><script>x</script>', "password": "x"}
    )

    assert "<script>x</script>" not in response.text
    assert 'value="&#34;&gt;&lt;script&gt;x&lt;/script&gt;"' in response.text


def test_login_from_other_site_is_rejected(login_client):
    response = login_client.post(
        "/login",
        data={"login_name": "hanako", "password": PASSWORD},
        headers={"Sec-Fetch-Site": "cross-site"},
    )

    assert response.status_code == 403


def session_token_from(response):
    """Set-Cookie から、session の札だけを取り出す。"""
    first = response.headers["set-cookie"].split("; ")[0]
    name, _, value = first.partition("=")
    assert name == "session"
    return value


async def test_login_success_redirects_to_top_with_session_cookie(db, login_client):
    await add_user(db)

    response = post_login(login_client, {"login_name": "hanako", "password": PASSWORD})

    assert response.status_code == 303
    assert response.headers["location"] == "/"
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "Secure" in cookie
    assert "SameSite=lax" in cookie
    assert "Max-Age=2592000" in cookie


async def test_login_success_cookie_token_is_in_sessions_for_that_user(
    db, login_client
):
    await add_user(db, "taro")
    hanako_id = await add_user(db, "hanako")

    response = post_login(login_client, {"login_name": "hanako", "password": PASSWORD})

    token = session_token_from(response)
    session = await auth.check_session(db, token, NOW)
    assert session["user_id"] == hanako_id


async def test_login_success_makes_new_token_each_time(db, login_client):
    await add_user(db)
    data = {"login_name": "hanako", "password": PASSWORD}

    first = session_token_from(post_login(login_client, data))
    second = session_token_from(post_login(login_client, data))

    assert first != second


async def test_login_with_capital_letters_succeeds(db, login_client):
    await add_user(db)

    response = post_login(login_client, {"login_name": "Hanako", "password": PASSWORD})

    assert response.status_code == 303
    assert response.headers["location"] == "/"


async def test_login_is_refused_while_locked_even_with_right_password(db, login_client):
    await add_user(db)
    for _ in range(auth.MAX_FAILED_LOGINS):
        post_login(login_client, {"login_name": "hanako", "password": "Wrong1234"})

    response = post_login(login_client, {"login_name": "hanako", "password": PASSWORD})

    assert response.status_code == 200
    assert f'<p role="alert">{LOGIN_FAILED_MESSAGE}</p>' in response.text
    assert "set-cookie" not in response.headers


async def logged_in_cookie(db, login_client):
    """hanako でログインして、ブラウザ役に札を覚えさせる。"""
    await add_user(db)
    post_login(login_client, {"login_name": "hanako", "password": PASSWORD})


def test_timeline_without_login_goes_to_login_page(login_client):
    response = login_client.get("/", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_timeline_with_unknown_token_goes_to_login_page(login_client):
    response = login_client.get(
        "/", headers={"Cookie": "session=unknown-token"}, follow_redirects=False
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/login"


async def test_timeline_after_login_shows_page_with_logout_button(db, login_client):
    await logged_in_cookie(db, login_client)

    response = login_client.get("/", follow_redirects=False)

    assert response.status_code == 200
    assert "<h1>ふたりの日記</h1>" in response.text
    assert '<form method="post" action="/logout">' in response.text
    assert "ログアウト" in response.text


async def test_login_then_follow_redirect_reaches_timeline(db, login_client):
    await add_user(db)

    response = login_client.post(
        "/login",
        data={"login_name": "hanako", "password": PASSWORD},
        headers=SAME_ORIGIN,
    )

    assert response.status_code == 200
    assert str(response.url) == "https://testserver/"
    assert '<form method="post" action="/logout">' in response.text


async def test_timeline_next_day_extends_cookie(db, login_client):
    await logged_in_cookie(db, login_client)
    app.dependency_overrides[get_now] = lambda: NOW + timedelta(days=1)

    response = login_client.get("/", follow_redirects=False)

    assert response.status_code == 200
    assert "Max-Age=2592000" in response.headers["set-cookie"]


async def test_timeline_same_day_does_not_set_cookie(db, login_client):
    await logged_in_cookie(db, login_client)

    response = login_client.get("/", follow_redirects=False)

    assert response.status_code == 200
    assert "set-cookie" not in response.headers


def post_logout(client, headers=SAME_ORIGIN):
    return client.post("/logout", headers=headers, follow_redirects=False)


async def count_sessions(db):
    row = await db.first("SELECT count(*) AS n FROM sessions")
    return row["n"]


async def test_logout_deletes_session_and_cookie_then_goes_to_login(db, login_client):
    await logged_in_cookie(db, login_client)
    assert await count_sessions(db) == 1

    response = post_logout(login_client)

    assert response.status_code == 303
    assert response.headers["location"] == "/login"
    cookie = response.headers["set-cookie"]
    assert cookie.startswith('session="";')
    assert "Max-Age=0" in cookie
    assert await count_sessions(db) == 0


async def test_after_logout_timeline_goes_to_login_page(db, login_client):
    await logged_in_cookie(db, login_client)

    post_logout(login_client)
    response = login_client.get("/", follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == "/login"


async def test_old_token_cannot_be_used_after_logout(db, login_client):
    await add_user(db)
    login = post_login(login_client, {"login_name": "hanako", "password": PASSWORD})
    token = session_token_from(login)

    post_logout(login_client)
    response = login_client.get(
        "/", headers={"Cookie": f"session={token}"}, follow_redirects=False
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/login"


async def test_logout_on_extend_day_does_not_set_cookie_again(db, login_client):
    await logged_in_cookie(db, login_client)
    app.dependency_overrides[get_now] = lambda: NOW + timedelta(days=1)

    response = post_logout(login_client)

    cookies = response.headers.get_list("set-cookie")
    assert len(cookies) == 1
    assert "Max-Age=0" in cookies[0]


async def test_logout_keeps_other_device_session(db, login_client):
    await add_user(db)
    data = {"login_name": "hanako", "password": PASSWORD}
    other_device = session_token_from(post_login(login_client, data))
    post_login(login_client, data)

    post_logout(login_client)

    assert await count_sessions(db) == 1
    session = await auth.check_session(db, other_device, NOW)
    assert session is not None


def test_logout_without_cookie_just_goes_to_login(login_client):
    response = post_logout(login_client)

    assert response.status_code == 303
    assert response.headers["location"] == "/login"


async def test_logout_from_other_site_is_rejected(db, login_client):
    await logged_in_cookie(db, login_client)

    response = post_logout(login_client, headers={"Sec-Fetch-Site": "cross-site"})

    assert response.status_code == 403
    assert await count_sessions(db) == 1


def test_logout_by_get_is_not_allowed(login_client):
    response = login_client.get("/logout", follow_redirects=False)

    assert response.status_code == 405
