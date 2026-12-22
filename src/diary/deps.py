"""ホールの段の下ごしらえ係: データベース・ペッパー・今の時刻・ログインしている人を用意して URL の関数に渡す"""

from datetime import datetime
from typing import Annotated

from fastapi import Depends, Request

from diary import auth, clock

# ログインの印を入れる Cookie の名前（app.py・pages.py でも使う）
SESSION_COOKIE = "session"
# ログイン画面の URL（ログインしていないときの移動先。app.py・pages.py でも使う）
LOGIN_URL = "/login"


def set_session_cookie(response, token):
    """ログインの印を Cookie に付ける。守りの設定（HttpOnly・Secure・SameSite=Lax・30 日）はここだけで決める。"""
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(auth.SESSION_LIFETIME.total_seconds()),
        secure=True,
        httponly=True,
        samesite="lax",
    )


def delete_session_cookie(response):
    """ログインの印の Cookie を消す（ログアウト）。設定は set_session_cookie とそろえる。"""
    response.delete_cookie(
        SESSION_COOKIE,
        secure=True,
        httponly=True,
        samesite="lax",
    )


async def get_db(request: Request):
    """リクエストごとに、データベースの窓口を作って渡す。テストでは SqliteDB に差しかえる。"""
    env = request.scope["env"]
    return request.app.state.make_db(env.DB)


async def get_pbkdf2(request: Request):
    """PBKDF2 の関数を渡す。本番は Web Crypto 版、テストでは hashlib 版に差しかえる。"""
    return request.app.state.pbkdf2


async def get_pepper(request: Request):
    """ペッパーを渡す。ない・空なら、ログインを通さずに止める（500）。"""
    env = request.scope["env"]
    pepper = getattr(env, "PEPPER", None)
    if not pepper:
        raise RuntimeError("PEPPER が設定されていません")
    return pepper


async def get_now():
    """今の日本時間を渡す。テストでは止めた時計に差しかえる。"""
    return clock.now()


async def get_current_user(
    request: Request,
    db: Annotated[object, Depends(get_db)],
    now: Annotated[datetime, Depends(get_now)],
):
    """Cookie のログインの印を確かめて、ログインしている人の user_id を渡す。期限を延ばす日なら延ばして request.state に印を置く。ログインしていなければ NotLoggedInError。"""
    token = request.cookies.get(SESSION_COOKIE)
    session = await auth.check_session(db, token, now)
    if await auth.extend_session_if_due(db, token, session, now):
        # 延ばしたことをミドルウェア（app.py）に伝える。Cookie はそこで付ける
        request.state.session_extended = True
    return session["user_id"]
