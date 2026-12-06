from html import escape

from workers import Response, WorkerEntrypoint


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        return await self.show_memos()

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
<ul>{items}</ul>
</body>
</html>"""
        return Response(html, headers={"Content-Type": "text/html; charset=utf-8"})
