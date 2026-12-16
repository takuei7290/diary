from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from diary.deps import SESSION_COOKIE, set_session_cookie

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


@app.get("/", response_class=HTMLResponse)
async def index():
    return "<h1>ふたりの日記</h1>"
