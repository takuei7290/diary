from fastapi.testclient import TestClient

from diary.app import app
from diary.pages import TEMPLATES_DIR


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
