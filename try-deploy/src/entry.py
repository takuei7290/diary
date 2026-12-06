from datetime import datetime, timedelta, timezone
from html import escape

from workers import Response, WorkerEntrypoint

JST = timezone(timedelta(hours=9))


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        if request.method == "POST":
            return await self.add_memo(request)
        return await self.show_memos()

    async def add_memo(self, request):
        form = await request.form_data()
        body = form.get("body")
        now = datetime.now(JST).isoformat()
        await (
            self.env.DB.prepare("INSERT INTO memos (body, created_at) VALUES (?, ?)")
            .bind(body, now)
            .run()
        )
        return Response.redirect(request.url, 303)

    async def show_memos(self):
        result = await self.env.DB.prepare(
            "SELECT body, created_at FROM memos ORDER BY id DESC"
        ).run()
        items = ""
        for row in result.results:
            items += f"<li>{escape(row['body'])}（{row['created_at']}）</li>"
        html = f"""<!doctype html>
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
        return Response(html, headers={"Content-Type": "text/html; charset=utf-8"})
