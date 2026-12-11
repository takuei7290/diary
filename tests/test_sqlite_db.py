"""sqlite3 用の窓口が、D1 の代わりとして正しく動くか。"""

import sqlite3

import pytest

from diary.errors import DuplicateError

NOW = "2026-12-07T08:00:00+09:00"
ADD_USER = (
    "INSERT INTO users (login_name, display_name, password_hash, locked_until)"
    " VALUES (?, ?, 'hash', ?)"
)
ADD_NOTEBOOK = "INSERT INTO notebooks (name) VALUES (?)"


async def test_tables_are_created_from_migrations(db):
    rows = await db.all(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
    )

    names = {row["name"] for row in rows}
    assert {"users", "notebooks", "memberships", "entries", "sessions"} <= names


async def test_all_returns_rows_as_dicts(db):
    await db.run(ADD_NOTEBOOK, ("ふたりの日記",))
    await db.run(ADD_NOTEBOOK, ("旅行",))

    rows = await db.all("SELECT id, name FROM notebooks ORDER BY id")

    assert rows == [{"id": 1, "name": "ふたりの日記"}, {"id": 2, "name": "旅行"}]


async def test_all_returns_empty_list_when_no_rows(db):
    rows = await db.all("SELECT id FROM notebooks")

    assert rows == []


async def test_first_returns_row_as_dict(db):
    await db.run(ADD_NOTEBOOK, ("ふたりの日記",))

    row = await db.first("SELECT id, name FROM notebooks WHERE id = ?", (1,))

    assert row == {"id": 1, "name": "ふたりの日記"}


async def test_first_returns_none_when_missing(db):
    row = await db.first("SELECT id FROM notebooks WHERE id = ?", (1,))

    assert row is None


async def test_run_returns_last_row_id_and_changes(db):
    await db.run(ADD_NOTEBOOK, ("1 冊目",))

    result = await db.run(ADD_NOTEBOOK, ("2 冊目",))

    assert result == {"last_row_id": 2, "changes": 1}


async def test_run_returns_number_of_changed_rows(db):
    await db.run(ADD_NOTEBOOK, ("1 冊目",))
    await db.run(ADD_NOTEBOOK, ("2 冊目",))

    result = await db.run("UPDATE notebooks SET name = ?", ("同じ名前",))

    assert result["changes"] == 2


async def test_run_raises_duplicate_error_on_unique(db):
    await db.run(ADD_USER, ("taro", "たろう", NOW))

    with pytest.raises(DuplicateError):
        await db.run(ADD_USER, ("taro", "もう 1 人のたろう", NOW))


async def test_run_keeps_check_failure_as_integrity_error(db):
    with pytest.raises(sqlite3.IntegrityError, match="CHECK") as caught:
        await db.run(ADD_NOTEBOOK, ("",))

    assert not isinstance(caught.value, DuplicateError)


async def test_run_rejects_missing_foreign_key(db):
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        await db.run("INSERT INTO memberships VALUES (?, ?)", (9, 9))


async def test_glob_pattern_up_to_50_chars_is_accepted(db):
    row = await db.first("SELECT 'a' GLOB ? AS matched", ("*" * 50,))

    assert row == {"matched": 1}


async def test_glob_pattern_over_50_chars_is_rejected(db):
    with pytest.raises(sqlite3.OperationalError, match="too complex"):
        await db.first("SELECT 'a' GLOB ?", ("*" * 51,))


async def test_batch_writes_all_statements(db):
    await db.batch(
        [
            (ADD_NOTEBOOK, ("1 冊目",)),
            (ADD_NOTEBOOK, ("2 冊目",)),
        ]
    )

    rows = await db.all("SELECT name FROM notebooks ORDER BY id")
    assert rows == [{"name": "1 冊目"}, {"name": "2 冊目"}]


async def test_batch_undoes_all_when_one_fails(db):
    await db.run(ADD_USER, ("taro", "たろう", NOW))

    with pytest.raises(DuplicateError):
        await db.batch(
            [
                (ADD_NOTEBOOK, ("書かれないノート",)),
                (ADD_USER, ("taro", "もう 1 人のたろう", NOW)),
            ]
        )

    assert await db.all("SELECT id FROM notebooks") == []


async def test_run_works_after_failed_batch(db):
    with pytest.raises(sqlite3.IntegrityError):
        await db.batch([(ADD_NOTEBOOK, ("",))])

    result = await db.run(ADD_NOTEBOOK, ("ふたりの日記",))

    assert result["changes"] == 1
