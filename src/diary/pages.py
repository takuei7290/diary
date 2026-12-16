"""ホールの段: 画面の URL。ルールを呼んで、テンプレートで HTML を返す"""

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from diary.deps import LOGIN_URL

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=TEMPLATES_DIR)
router = APIRouter()


@router.get(LOGIN_URL, response_class=HTMLResponse)
async def login_page(request: Request):
    """ログイン画面を出す。"""
    return templates.TemplateResponse(
        request, "login.html", {"error": None, "login_name": ""}
    )
