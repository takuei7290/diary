"""運用のコマンド（scripts/）が D1 を使うための共通部品。wrangler d1 execute を呼ぶ"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WRANGLER = ROOT / "node_modules" / "wrangler" / "bin" / "wrangler.js"
DATABASE = "diary"


def sql_text(value):
    """文字列を、SQL に入れられる形 CAST(X'16進数' AS TEXT) にする。

    値は 0-9a-f の文字だけになるので、どんな文字が入っていても SQL の命令として読まれない
    """
    return f"CAST(X'{value.encode().hex()}' AS TEXT)"


def wrangler_args(sql, remote):
    """wrangler d1 execute に渡す引数のリストを作る。remote が True なら本番、False なら手元"""
    where = "--remote" if remote else "--local"
    return [
        "node",
        str(WRANGLER),
        "d1",
        "execute",
        DATABASE,
        where,
        "--command",
        sql,
    ]
