"""scripts/create_account.py: アカウントを作るコマンド。"""

import asyncio
import getpass
from datetime import datetime

import pytest

import create_account
from create_account import (
    DEV_VARS,
    NOTEBOOK_NAME,
    account_statements,
    local_pepper,
    name_problems,
    parse_args,
)
from d1 import ROOT, D1Error
from diary import clock
from diary.errors import DuplicateError
from diary.passwords import pbkdf2, verify_password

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


# --- parse_args: コマンドの後ろを読み分ける ---


def test_parse_args_writes_to_local_by_default():
    args = parse_args(["hanako", "花子"])

    assert (args.login_name, args.display_name, args.remote) == (
        "hanako",
        "花子",
        False,
    )


@pytest.mark.parametrize(
    "argv",
    [
        pytest.param(["--remote", "hanako", "花子"], id="flag-first"),
        pytest.param(["hanako", "花子", "--remote"], id="flag-last"),
    ],
)
def test_parse_args_writes_to_remote_only_with_flag(argv):
    args = parse_args(argv)

    assert (args.login_name, args.display_name, args.remote) == ("hanako", "花子", True)


def test_parse_args_stops_when_display_name_is_missing(capsys):
    with pytest.raises(SystemExit) as stopped:
        parse_args(["hanako"])

    assert stopped.value.code == 2
    assert "display_name" in capsys.readouterr().err


# --- local_pepper: 手元の .dev.vars から PEPPER を読む。本物の .dev.vars は読まない ---


def test_dev_vars_is_dev_vars_at_root():
    # pywrangler dev が読むのと同じ、ルートの .dev.vars
    assert DEV_VARS == ROOT / ".dev.vars"


def test_local_pepper_reads_pepper_line(tmp_path):
    path = tmp_path / ".dev.vars"
    path.write_bytes(b"# PEPPER=comment\r\nAPP_ENV=development\r\nPEPPER= abc123 \r\n")

    assert local_pepper(path) == "abc123"


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("APP_ENV=development\nPEPPER=\n", id="empty-value"),
        pytest.param("APP_ENV=development\n", id="no-pepper-line"),
        pytest.param("# PEPPER=abc123\n", id="only-comment"),
        pytest.param("PEPPER_OLD=abc123\n", id="other-name"),
    ],
)
def test_local_pepper_returns_empty_without_pepper(tmp_path, text):
    path = tmp_path / ".dev.vars"
    path.write_text(text, encoding="utf-8")

    assert local_pepper(path) == ""


def test_local_pepper_returns_empty_without_file(tmp_path):
    assert local_pepper(tmp_path / ".dev.vars") == ""


# --- main: コマンドの本体。キーボード・.dev.vars・wrangler・時計は差しかえる ---
# main は中で asyncio.run を使うので、main を呼ぶテストは async にしない

LOCAL_PEPPER = "local-pepper"
REMOTE_PEPPER = "remote-pepper"
PASSWORD = "Abcdef12"
FIXED_NOW = datetime(2026, 12, 11, 8, 0, 5, 123456, tzinfo=clock.JST)


@pytest.fixture
def command(monkeypatch, tmp_path):
    """main を動かすための差しかえ一式。answers に getpass の答えを順に入れる。"""

    class Command:
        def __init__(self):
            self.answers = []
            self.prompts = []
            self.sql_runs = []
            self.statement_args = []
            self.run_error = None

        def getpass(self, prompt=""):
            self.prompts.append(prompt)
            return self.answers.pop(0)

        def run_sql(self, sql, remote):
            self.sql_runs.append((sql, remote))
            if self.run_error:
                raise self.run_error

        def account_statements(self, *args):
            self.statement_args.append(args)
            # 差しかえる前の本物（import した名前）を呼ぶ
            return account_statements(*args)

    fake = Command()
    dev_vars = tmp_path / ".dev.vars"
    dev_vars.write_text(
        f"APP_ENV=development\nPEPPER={LOCAL_PEPPER}\n", encoding="utf-8"
    )

    monkeypatch.setattr(getpass, "getpass", fake.getpass)
    monkeypatch.setattr(create_account, "DEV_VARS", dev_vars)
    monkeypatch.setattr(create_account, "run_sql", fake.run_sql)
    monkeypatch.setattr(create_account, "account_statements", fake.account_statements)
    monkeypatch.setattr(clock, "now", lambda: FIXED_NOW)
    return fake


def test_main_creates_account_in_local_d1(command, capsys):
    command.answers = [PASSWORD, PASSWORD]

    assert create_account.main(["hanako", "花子"]) == 0

    # パスワードだけを 2 回聞く（手元のペッパーは .dev.vars から）
    assert len(command.prompts) == 2
    # 3 文をつないで、手元に 1 回だけ流す
    login_name, display_name, password_hash, now = command.statement_args[0]
    assert command.sql_runs == [
        (
            "\n".join(account_statements(*command.statement_args[0])),
            False,
        )
    ]
    assert (login_name, display_name, now) == (
        "hanako",
        "花子",
        "2026-12-11T08:00:05+09:00",
    )
    # .dev.vars のペッパーで作ったハッシュなので、手元のアプリでログインできる
    assert asyncio.run(verify_password(PASSWORD, password_hash, LOCAL_PEPPER, pbkdf2))
    assert "手元" in capsys.readouterr().out


def test_main_asks_remote_pepper_first_and_writes_to_remote(command):
    command.answers = [REMOTE_PEPPER, PASSWORD, PASSWORD]

    assert create_account.main(["--remote", "hanako", "花子"]) == 0

    assert len(command.prompts) == 3
    assert "ペッパー" in command.prompts[0]
    _, remote = command.sql_runs[0]
    assert remote is True
    # .dev.vars ではなく、聞いたペッパーで作っている
    password_hash = command.statement_args[0][2]
    assert asyncio.run(verify_password(PASSWORD, password_hash, REMOTE_PEPPER, pbkdf2))


def test_main_never_shows_password_or_pepper(command, capsys):
    command.answers = [REMOTE_PEPPER, PASSWORD, PASSWORD]

    create_account.main(["--remote", "hanako", "花子"])

    shown = capsys.readouterr()
    for secret in [PASSWORD, REMOTE_PEPPER, command.statement_args[0][2]]:
        assert secret not in shown.out + shown.err


def test_main_stops_before_asking_when_names_are_bad(command, capsys):
    assert create_account.main(["Hanako", "花子"]) == 1

    assert command.prompts == []
    assert command.sql_runs == []
    assert "小文字の英数字" in capsys.readouterr().err


@pytest.mark.parametrize(
    "dev_vars_text",
    [
        pytest.param(None, id="no-file"),
        pytest.param("PEPPER=\n", id="empty-pepper"),
    ],
)
def test_main_stops_before_asking_password_without_local_pepper(
    command, capsys, dev_vars_text
):
    if dev_vars_text is None:
        create_account.DEV_VARS.unlink()
    else:
        create_account.DEV_VARS.write_text(dev_vars_text, encoding="utf-8")

    assert create_account.main(["hanako", "花子"]) == 1

    assert command.prompts == []
    assert command.sql_runs == []
    assert "ペッパーがありません" in capsys.readouterr().err


def test_main_stops_when_remote_pepper_is_empty(command, capsys):
    command.answers = [""]

    assert create_account.main(["--remote", "hanako", "花子"]) == 1

    assert len(command.prompts) == 1
    assert command.sql_runs == []
    assert "ペッパーがありません" in capsys.readouterr().err


def test_main_stops_when_two_passwords_differ(command, capsys):
    command.answers = [PASSWORD, PASSWORD + "3"]

    assert create_account.main(["hanako", "花子"]) == 1

    assert command.sql_runs == []
    assert "ちがいます" in capsys.readouterr().err


def test_main_stops_when_password_breaks_rules(command, capsys):
    command.answers = ["abc", "abc"]

    assert create_account.main(["hanako", "花子"]) == 1

    assert command.sql_runs == []
    assert "8文字以上" in capsys.readouterr().err


def test_main_tells_when_login_name_is_taken(command, capsys):
    command.answers = [PASSWORD, PASSWORD]
    command.run_error = DuplicateError("UNIQUE constraint failed: users.login_name")

    assert create_account.main(["hanako", "花子"]) == 1

    assert "hanako はもう使われています" in capsys.readouterr().err


def test_main_shows_wrangler_error_when_d1_fails(command, capsys):
    command.answers = [PASSWORD, PASSWORD]
    command.run_error = D1Error("Couldn't find a D1 DB")

    assert create_account.main(["hanako", "花子"]) == 1

    err = capsys.readouterr().err
    assert "D1 に書けませんでした" in err
    assert "Couldn't find a D1 DB" in err
