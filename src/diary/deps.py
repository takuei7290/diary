"""ホールの段の下ごしらえ係: データベース・ペッパー・今の時刻・ログインしている人を用意して URL の関数に渡す"""

from fastapi import Request


async def get_db(request: Request):
    """リクエストごとに、データベースの窓口を作って渡す。テストでは SqliteDB に差しかえる。"""
    env = request.scope["env"]
    return request.app.state.make_db(env.DB)
