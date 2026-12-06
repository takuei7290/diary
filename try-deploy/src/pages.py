from html import escape


def render_memos_page(rows):
    items = ""
    for row in rows:
        items += f"<li>{escape(row['body'])}（{row['created_at']}）</li>"
    return f"""<!doctype html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>try-deploy</title>
</head>
<body>
<h1>メモ</h1>
<form method="post">
<textarea name="body"></textarea>
<button>保存</button>
</form>
<ul>{items}</ul>
</body>
</html>"""
