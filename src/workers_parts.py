"""Workers でしか動かない部品（Web Crypto の PBKDF2・D1 の変換プラグ）。entry.py が app.state に入れる"""

from contextlib import contextmanager

from js import Object, crypto
from pyodide.ffi import JsException, to_js

from diary.errors import DuplicateError


async def pbkdf2(password, salt, iterations):
    """Web Crypto 版の PBKDF2-SHA256。32 バイトを返す。手元版は passwords.pbkdf2"""
    key = await crypto.subtle.importKey(
        "raw", to_js(password), "PBKDF2", False, to_js(["deriveBits"])
    )
    params = to_js(
        {
            "name": "PBKDF2",
            "hash": "SHA-256",
            "salt": to_js(salt),
            "iterations": iterations,
        },
        dict_converter=Object.fromEntries,
    )
    bits = await crypto.subtle.deriveBits(params, key, 256)
    return bytes(bits.to_py())


@contextmanager
def _duplicate_as_error():
    """UNIQUE に引っかかったときだけ DuplicateError に直す。CHECK・外部キーなどはそのまま。"""
    try:
        yield
    except JsException as error:
        if "UNIQUE constraint failed" in str(error):
            raise DuplicateError(str(error)) from error
        raise


class D1DB:
    """D1 を、アプリが使う窓口（all・first・run・batch）の形で包む。テスト用は tests/sqlite_db.py"""

    def __init__(self, d1):
        self._d1 = d1

    def _statement(self, sql, params):
        return self._d1.prepare(sql).bind(*params)

    async def first(self, sql, params=()):
        """最初の 1 行を dict で返す。なければ None。"""
        row = await self._statement(sql, params).first()
        if row is None:
            return None
        return dict(row)

    async def all(self, sql, params=()):
        """全部の行を dict のリストで返す。なければ空のリスト。"""
        result = await self._statement(sql, params).all()
        return [dict(row) for row in result.results]

    async def run(self, sql, params=()):
        """書きこむ。保存した行の番号と、変わった行の数を返す（SqliteDB と同じキー）。"""
        with _duplicate_as_error():
            result = await self._statement(sql, params).run()
        return {
            "last_row_id": result.meta.last_row_id,
            "changes": result.meta.changes,
        }

    async def batch(self, statements):
        """[(sql, 値), ...] をまとめて書く。1 つでも失敗したら全部なかったことにする。"""
        with _duplicate_as_error():
            await self._d1.batch(
                [self._statement(sql, params) for sql, params in statements]
            )
