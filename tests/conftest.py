import pytest
from sqlite_db import SqliteDB


@pytest.fixture
def db():
    """テストごとに、表を作ったばかりの空のデータベースを渡す。"""
    database = SqliteDB()
    yield database
    database.close()
