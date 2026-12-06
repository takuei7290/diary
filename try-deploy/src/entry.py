from datetime import datetime, timedelta, timezone

from pages import render_memos_page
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
        html = render_memos_page(result.results)
        return Response(html, headers={"Content-Type": "text/html; charset=utf-8"})
