from fastapi import FastAPI
from fastapi.responses import HTMLResponse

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


@app.get("/", response_class=HTMLResponse)
async def index():
    return "<h1>ふたりの日記</h1>"
