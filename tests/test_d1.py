"""scripts/d1.py: 運用のコマンドが D1 を使うための共通部品。"""

import re
import subprocess

import pytest

from d1 import ROOT, WRANGLER, D1Error, run_sql, sql_text, wrangler_args
from diary.errors import DuplicateError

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


# --- run_sql: wrangler を動かす。本物の wrangler は CI にないので、subprocess.run を差しかえる ---


@pytest.fixture
def fake_run(monkeypatch):
    """subprocess.run の偽物。呼ばれ方を calls に残し、result の値を返す。"""

    class FakeRun:
        def __init__(self):
            self.calls = []
            self.result = {"returncode": 0, "stdout": "", "stderr": ""}

        def __call__(self, args, **kwargs):
            self.calls.append((args, kwargs))
            return subprocess.CompletedProcess(args, **self.result)

    fake = FakeRun()
    monkeypatch.setattr(subprocess, "run", fake)
    return fake


def test_run_sql_runs_wrangler_at_root_without_shell(fake_run):
    run_sql("SELECT 1", remote=False)

    assert fake_run.calls == [
        (
            wrangler_args("SELECT 1", remote=False),
            {
                "cwd": ROOT,
                "capture_output": True,
                "encoding": "utf-8",
                "check": False,
            },
        )
    ]


def test_run_sql_passes_remote_to_wrangler_args(fake_run):
    run_sql("SELECT 1", remote=True)

    args, _ = fake_run.calls[0]
    assert "--remote" in args


def test_run_sql_returns_quietly_when_wrangler_succeeds(fake_run):
    # 成功でも stderr に注意書きが出ることがある。終了コードが 0 なら止めない
    fake_run.result = {"returncode": 0, "stdout": "ok", "stderr": "warning"}

    assert run_sql("SELECT 1", remote=False) is None


def test_run_sql_raises_d1_error_with_stderr_when_wrangler_fails(fake_run):
    fake_run.result = {
        "returncode": 1,
        "stdout": "Executing on local database diary",
        "stderr": "CHECK constraint failed: name <> ''",
    }

    with pytest.raises(D1Error, match="CHECK constraint failed"):
        run_sql("INSERT INTO notebooks (name) VALUES ('')", remote=False)


def test_run_sql_raises_duplicate_error_when_unique_fails(fake_run):
    fake_run.result = {
        "returncode": 1,
        "stdout": "",
        "stderr": "UNIQUE constraint failed: users.login_name: SQLITE_CONSTRAINT",
    }

    with pytest.raises(DuplicateError, match="users.login_name"):
        run_sql("INSERT INTO users ...", remote=False)


def test_run_sql_does_not_treat_success_output_as_duplicate(fake_run):
    # 成功したときは、出力にたまたま同じ文があっても止めない
    fake_run.result = {
        "returncode": 0,
        "stdout": "UNIQUE constraint failed",
        "stderr": "UNIQUE constraint failed",
    }

    assert run_sql("SELECT 1", remote=False) is None
