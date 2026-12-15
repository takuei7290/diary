import asgi
from workers import WorkerEntrypoint

from diary.app import app
from workers_parts import D1DB, pbkdf2

# Workers でしか動かない部品を、アプリの持ち物入れに置く（deps.py が取り出す）
app.state.make_db = D1DB
app.state.pbkdf2 = pbkdf2


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        return await asgi.fetch(app, request.js_object, self.env)
