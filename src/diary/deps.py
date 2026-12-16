"""ホールの段の下ごしらえ係: データベース・ペッパー・今の時刻・ログインしている人を用意して URL の関数に渡す"""

from fastapi import Request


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
