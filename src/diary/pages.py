"""ホールの段: 画面の URL。ルールを呼んで、テンプレートで HTML を返す"""

from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from diary import auth
from diary.deps import (
    LOGIN_URL,
    SESSION_COOKIE,
    delete_session_cookie,
    get_current_user,
    get_db,
    get_now,
    get_pbkdf2,
    get_pepper,
    set_session_cookie,
)
from diary.errors import LoginFailedError

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=TEMPLATES_DIR)
router = APIRouter()
LOGIN_FAILED_MESSAGE = "ログイン名かパスワードがちがいます"


@router.get(LOGIN_URL, response_class=HTMLResponse)
async def login_page(request: Request):
    """ログイン画面を出す。"""
    return templates.TemplateResponse(
        request, "login.html", {"error": None, "login_name": ""}
    )


@router.post(LOGIN_URL, response_class=HTMLResponse)
async def login(
    request: Request,
    db: Annotated[object, Depends(get_db)],
    pepper: Annotated[str, Depends(get_pepper)],
    pbkdf2_func: Annotated[object, Depends(get_pbkdf2)],
    now: Annotated[datetime, Depends(get_now)],
    login_name: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
):
    """ログイン名とパスワードを確かめる。合っていれば番号札を Cookie に入れてトップページへ、ちがえばメッセージ付きでログイン画面を出しなおす。"""
    try:
        user = await auth.authenticate(
            db, login_name, password, pepper, pbkdf2_func, now
        )
    except LoginFailedError:
        return templates.TemplateResponse(
            request,
            "login.html",
            {"error": LOGIN_FAILED_MESSAGE, "login_name": login_name},
        )
    token = await auth.create_session(db, user["id"], now)
    response = RedirectResponse("/", status_code=303)
    set_session_cookie(response, token)
    return response


@router.get("/", response_class=HTMLResponse)
async def timeline(
    request: Request,
    user_id: Annotated[int, Depends(get_current_user)],
):
    """タイムライン（トップページ）。ログインしていなければログイン画面へ。日記の一覧は Step 8 で作る。"""
    return templates.TemplateResponse(request, "timeline.html", {})


@router.post("/logout")
async def logout(
    request: Request,
    db: Annotated[object, Depends(get_db)],
):
    """ログアウト。台帳から札を消し、Cookie も消してログイン画面へ。get_current_user は使わない（延長の Cookie を付けなおさないため）。"""
    token = request.cookies.get(SESSION_COOKIE)
    await auth.logout(db, token)
    response = RedirectResponse(LOGIN_URL, status_code=303)
    delete_session_cookie(response)
    return response
