"""運用のコマンド（scripts/）が D1 を使うための共通部品。wrangler d1 execute を呼ぶ"""


def sql_text(value):
    """文字列を、SQL に入れられる形 CAST(X'16進数' AS TEXT) にする。

    値は 0-9a-f の文字だけになるので、どんな文字が入っていても SQL の命令として読まれない
    """
    return f"CAST(X'{value.encode().hex()}' AS TEXT)"
