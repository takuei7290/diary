from fastapi import FastAPI
from fastapi.responses import HTMLResponse, RedirectResponse

from diary.deps import LOGIN_URL, SESSION_COOKIE, set_session_cookie
from diary.errors import NotLoggedInError

SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
}

HSTS_VALUE = "max-age=31536000"

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def add_security_headers(request, call_next):
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    env = request.scope.get("env")
    app_env = getattr(env, "APP_ENV", None)
    if app_env != "development":
        response.headers["Strict-Transport-Security"] = HSTS_VALUE
    return response


@app.middleware("http")
async def extend_session_cookie(request, call_next):
    """ログインの期限を延ばしたリクエスト（deps.py が印を置く）なら、出口で Cookie も 30 日に延ばす。"""
    response = await call_next(request)
    if getattr(request.state, "session_extended", False):
        set_session_cookie(response, request.cookies[SESSION_COOKIE])
    return response


@app.exception_handler(NotLoggedInError)
async def redirect_to_login(request, exc):
    """ログインしていない（NotLoggedInError）なら、ログイン画面へ移動させる。"""
    return RedirectResponse(LOGIN_URL, status_code=303)


@app.get("/", response_class=HTMLResponse)
async def index():
    return "<h1>ふたりの日記</h1>"
