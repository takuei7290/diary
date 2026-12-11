"""テスト用の D1 の代わり。sqlite3 を、アプリが使う窓口（all・first・run・batch）の形で包む。"""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from diary.errors import DuplicateError

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"

# D1 は GLOB・LIKE の型紙を 50 文字までしか受け付けない。sqlite3 の初期値は 50,000 文字
LIKE_PATTERN_LENGTH = 50


def _dict_row(cursor, row):
    """行を、欄の名前をキーにした dict にする（D1 の行と同じ形）。"""
    return {column[0]: value for column, value in zip(cursor.description, row)}


@contextmanager
def _duplicate_as_error():
    """UNIQUE に引っかかったときだけ DuplicateError に直す。CHECK・外部キーなどはそのまま。"""
    try:
        yield
    except sqlite3.IntegrityError as error:
        if "UNIQUE constraint failed" in str(error):
            raise DuplicateError(str(error)) from error
        raise


class SqliteDB:
    """メモリの中に作る、テスト 1 つぶんのデータベース。"""

    def __init__(self):
        # autocommit=True: D1 と同じく 1 文ずつ確定する。まとめるのは batch だけ
        # check_same_thread=False: TestClient はアプリを別のスレッドで動かすため
        self._conn = sqlite3.connect(
            ":memory:", check_same_thread=False, autocommit=True
        )
        self._conn.row_factory = _dict_row
        # D1 にそろえる（D1 は外部キーを最初から確かめる。sqlite3 は確かめない）
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.setlimit(
            sqlite3.SQLITE_LIMIT_LIKE_PATTERN_LENGTH, LIKE_PATTERN_LENGTH
        )
        for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
            self._conn.executescript(path.read_text(encoding="utf-8"))

    def close(self):
        self._conn.close()

    async def all(self, sql, params=()):
        """全部の行を dict のリストで返す。なければ空のリスト。"""
        return self._conn.execute(sql, params).fetchall()

    async def first(self, sql, params=()):
        """最初の 1 行を dict で返す。なければ None。"""
        return self._conn.execute(sql, params).fetchone()

    async def run(self, sql, params=()):
        """書きこむ。保存した行の番号と、変わった行の数を返す（D1 の meta と同じキー）。"""
        with _duplicate_as_error():
            cursor = self._conn.execute(sql, params)
        return {"last_row_id": cursor.lastrowid, "changes": cursor.rowcount}

    async def batch(self, statements):
        """[(sql, 値), ...] をまとめて書く。1 つでも失敗したら全部なかったことにする。"""
        with _duplicate_as_error():
            self._conn.execute("BEGIN")
            try:
                for sql, params in statements:
                    self._conn.execute(sql, params)
            except Exception:
                self._conn.execute("ROLLBACK")
                raise
            self._conn.execute("COMMIT")
