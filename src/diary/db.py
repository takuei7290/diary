"""データベースの段: SQL を書いた関数（SQL を書くのはこのファイルだけ）"""


async def find_user_by_login_name(db, login_name):
    """ログイン名でユーザーを探す。いれば dict、いなければ None を返す"""
    return await db.first(
        "SELECT id, display_name, password_hash, failed_login_count, locked_until"
        " FROM users WHERE login_name = ?",
        (login_name,),
    )


async def update_login_failures(db, user_id, failed_login_count, locked_until):
    """番号 user_id のユーザー の失敗回数と locked_until を書きかえる"""
    await db.run(
        "UPDATE users SET failed_login_count = ?, locked_until = ? WHERE id = ?",
        (failed_login_count, locked_until, user_id),
    )


async def add_session(db, token_hash, user_id, created_at, expires_at):
    """sessionsにログインの印の行を 1 つ足す"""
    await db.run(
        "INSERT INTO sessions (token_hash, user_id, created_at, expires_at)"
        " VALUES (?, ?, ?, ?)",
        (token_hash, user_id, created_at, expires_at),
    )


async def find_session(db, token_hash):
    """印のハッシュでログインの印の行を探す。いれば dict、いなければ None を返す"""
    return await db.first(
        "SELECT user_id, expires_at FROM sessions WHERE token_hash = ?",
        (token_hash,),
    )


async def extend_session(db, token_hash, expires_at):
    """印のハッシュが token_hash の行の expires_at を書きかえる（期限を延ばす）"""
    await db.run(
        "UPDATE sessions SET expires_at = ? WHERE token_hash = ?",
        (expires_at, token_hash),
    )


async def delete_session(db, token_hash):
    """印のハッシュが token_hash の行を 消す（ログアウト）。なければ何もしない"""
    await db.run(
        "DELETE FROM sessions WHERE token_hash = ?",
        (token_hash,),
    )


async def delete_expired_sessions(db, now):
    """expires_at が now と同じか前の行を、だれの印でも全部消す（期限切れの掃除）"""
    await db.run(
        "DELETE FROM sessions WHERE expires_at <= ?",
        (now,),
    )
