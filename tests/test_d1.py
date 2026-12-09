"""scripts/d1.py: 運用のコマンドが D1 を使うための共通部品。"""

import re

import pytest

from d1 import ROOT, WRANGLER, sql_text, wrangler_args

# sql_text が返してよい形。X'…' の中は 0-9a-f だけ
SAFE_SQL_TEXT = re.compile(r"CAST\(X'[0-9a-f]*' AS TEXT\)")

VALUES = [
    pytest.param("hanako", id="ascii"),
    pytest.param("花子😊", id="japanese-and-emoji"),
    pytest.param("", id="empty"),
    pytest.param("O'Reilly", id="single-quote"),
    pytest.param("x'); DROP TABLE users; --", id="injection"),
    pytest.param('"\\%_\n\t', id="other-special-chars"),
]


def test_sql_text_writes_utf8_bytes_as_hex():
    # "A" は UTF-8 で 0x41、"花" は 0xe8 0x8a 0xb1
    assert sql_text("A花") == "CAST(X'41e88ab1' AS TEXT)"


@pytest.mark.parametrize("value", VALUES)
def test_sql_text_puts_only_hex_digits_in_sql(value):
    assert SAFE_SQL_TEXT.fullmatch(sql_text(value))


@pytest.mark.parametrize("value", VALUES)
async def test_sql_text_gives_back_same_text_in_sqlite(db, value):
    row = await db.first(
        f"SELECT {sql_text(value)} AS v, typeof({sql_text(value)}) AS t"
    )

    assert row == {"v": value, "t": "text"}


async def test_sql_text_can_be_stored_in_strict_text_column(db):
    name = "x'); DROP TABLE notebooks; --"

    await db.run(f"INSERT INTO notebooks (name) VALUES ({sql_text(name)})")

    # 表は消えず、値はただの文字として入っている
    assert await db.all("SELECT name FROM notebooks") == [{"name": name}]


# --- wrangler_args: wrangler d1 execute に渡す引数 ---


def test_wrangler_args_for_local():
    assert wrangler_args("SELECT 1", remote=False) == [
        "node",
        str(WRANGLER),
        "d1",
        "execute",
        "diary",
        "--local",
        "--command",
        "SELECT 1",
    ]


def test_wrangler_args_uses_remote_only_when_asked():
    args = wrangler_args("SELECT 1", remote=True)

    assert "--remote" in args
    assert "--local" not in args


def test_wrangler_args_passes_sql_as_one_item_without_changes():
    # 空白・引用符・% が入っていても、切れたり書きかえられたりせず 1 マスに入る
    sql = "SELECT '100%PATH%' AS x; SELECT \"a b\""

    assert wrangler_args(sql, remote=False)[-1] == sql


def test_wrangler_points_to_wrangler_in_node_modules():
    # ルートの node_modules の wrangler（package-lock.json で固定した版）を指している。
    # CI は npm ci をしないので、ファイルがあるかは確かめない
    assert WRANGLER.relative_to(ROOT).as_posix() == (
        "node_modules/wrangler/bin/wrangler.js"
    )
    assert (ROOT / "wrangler.jsonc").is_file()
