"""scripts/create_account.py: アカウントを作るコマンド。"""

import pytest

from create_account import NOTEBOOK_NAME, account_statements, name_problems
from diary.errors import DuplicateError

# --- name_problems: ログイン名・表示名のルール ---


@pytest.mark.parametrize(
    ("login_name", "display_name"),
    [
        pytest.param("hanako2026", "花子", id="lowercase-and-digits"),
        pytest.param("2026", "花子😊", id="digits-only-and-emoji"),
        pytest.param("hanako", " 花子　", id="display-name-with-spaces-around"),
    ],
)
def test_name_problems_accepts_good_names(login_name, display_name):
    assert name_problems(login_name, display_name) == []


@pytest.mark.parametrize(
    "login_name",
    [
        pytest.param("Hanako", id="uppercase"),
        pytest.param("はなこ", id="japanese"),
        pytest.param("ｈａｎａｋｏ", id="full-width"),
        pytest.param("hana ko", id="space"),
        pytest.param("hana_ko", id="symbol"),
        pytest.param("hanako\n", id="newline-at-end"),
    ],
)
def test_name_problems_rejects_login_name_with_other_chars(login_name):
    problems = name_problems(login_name, "花子")

    assert len(problems) == 1
    assert "小文字の英数字" in problems[0]


def test_name_problems_reports_only_empty_for_empty_login_name():
    # 空のときは「入れてください」だけ。文字のルールまでは言わない
    problems = name_problems("", "花子")

    assert len(problems) == 1
    assert "ログイン名を入れて" in problems[0]


@pytest.mark.parametrize(
    "display_name",
    [
        pytest.param("", id="empty"),
        pytest.param("   ", id="half-width-spaces"),
        pytest.param("　", id="full-width-space"),
        pytest.param("\n\t", id="newline-and-tab"),
    ],
)
def test_name_problems_rejects_blank_display_name(display_name):
    problems = name_problems("hanako", display_name)

    assert len(problems) == 1
    assert "表示名を入れて" in problems[0]


def test_name_problems_reports_login_name_and_display_name_at_once():
    problems = name_problems("Hanako", "")

    assert len(problems) == 2
    assert "小文字の英数字" in problems[0]
    assert "表示名を入れて" in problems[1]


# --- account_statements: 3 つの表に書く SQL。テスト用の sqlite3 に流して確かめる ---

NOW = "2026-12-11T08:00:00+09:00"
HASH = "pbkdf2_sha256$100000$" + "00" * 16 + "$" + "11" * 32


async def create(db, login_name, display_name="花子"):
    """account_statements の SQL を、D1 の 1 回の実行と同じく batch でまとめて流す。"""
    statements = account_statements(login_name, display_name, HASH, NOW)
    await db.batch([(sql, ()) for sql in statements])


async def test_account_statements_writes_user_notebook_and_membership(db):
    await create(db, "hanako", "花子😊")

    assert await db.all("SELECT * FROM users") == [
        {
            "id": 1,
            "login_name": "hanako",
            "display_name": "花子😊",
            "password_hash": HASH,
            "failed_login_count": 0,
            "locked_until": NOW,
        }
    ]
    assert await db.all("SELECT * FROM notebooks") == [{"id": 1, "name": NOTEBOOK_NAME}]
    assert await db.all("SELECT * FROM memberships") == [
        {"user_id": 1, "notebook_id": 1}
    ]


async def test_account_statements_puts_second_user_in_same_notebook(db):
    await create(db, "hanako")
    await create(db, "taro", "太郎")

    assert await db.all("SELECT id FROM notebooks") == [{"id": 1}]
    assert await db.all(
        "SELECT user_id, notebook_id FROM memberships ORDER BY user_id"
    ) == [
        {"user_id": 1, "notebook_id": 1},
        {"user_id": 2, "notebook_id": 1},
    ]


async def test_account_statements_uses_first_notebook_when_some_exist(db):
    # ノートがもうあれば作らず、いちばん小さい番号のノートに入れる
    await db.run("INSERT INTO notebooks (name) VALUES ('前からあるノート')")
    await db.run("INSERT INTO notebooks (name) VALUES ('2 つ目のノート')")

    await create(db, "hanako")

    assert await db.first("SELECT count(*) AS n FROM notebooks") == {"n": 2}
    assert await db.all("SELECT notebook_id FROM memberships") == [{"notebook_id": 1}]


async def test_account_statements_undoes_everything_when_login_name_is_taken(db):
    await create(db, "hanako")

    with pytest.raises(DuplicateError):
        await create(db, "hanako", "別の人")

    assert await db.first("SELECT count(*) AS n FROM users") == {"n": 1}
    assert await db.first("SELECT count(*) AS n FROM memberships") == {"n": 1}


def test_account_statements_puts_every_value_through_sql_text():
    # 値がそのまま SQL に出ていたら、sql_text を通し忘れている
    sql = "\n".join(
        account_statements("hanako", "x'); DROP TABLE users; --", HASH, NOW)
    )

    for value in ["hanako", "DROP TABLE", HASH, NOW, NOTEBOOK_NAME]:
        assert value not in sql


async def test_account_statements_keeps_tricky_display_name_as_text(db):
    await create(db, "hanako", "x'); DROP TABLE users; --")

    assert await db.all("SELECT display_name FROM users") == [
        {"display_name": "x'); DROP TABLE users; --"}
    ]
