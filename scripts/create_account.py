"""アカウントを作るコマンド。ユーザー・ノート・メンバーを D1 に書く

使い方（ルートで）:
    uv run --locked python scripts/create_account.py <ログイン名> <表示名>          # 手元の D1
    uv run --locked python scripts/create_account.py --remote <ログイン名> <表示名> # 本番の D1
"""

import string
import sys
from pathlib import Path

# scripts/ から src/diary を import できるように、src/ を探す場所に足す
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from d1 import sql_text

LOGIN_NAME_CHARS = string.ascii_lowercase + string.digits
NOTEBOOK_NAME = "ふたりの日記"


def name_problems(login_name, display_name):
    """ログイン名・表示名のルールに合わない所を、メッセージのリストで返す。合っていれば空のリスト"""
    problems = []
    if login_name == "":
        problems.append("ログイン名を入れてください")
    elif not all(c in LOGIN_NAME_CHARS for c in login_name):
        problems.append("ログイン名は小文字の英数字（a〜z・0〜9）だけにしてください")
    if display_name.strip() == "":
        problems.append("表示名を入れてください")
    return problems


def account_statements(login_name, display_name, password_hash, now):
    """アカウントを作る SQL を、1 文ずつのリストで返す。now は locked_until に入れる今の時刻"""
    add_user = (
        "INSERT INTO users (login_name, display_name, password_hash, locked_until)"
        f" VALUES ({sql_text(login_name)}, {sql_text(display_name)},"
        f" {sql_text(password_hash)}, {sql_text(now)});"
    )
    add_notebook = (
        "INSERT INTO notebooks (name)"
        f" SELECT {sql_text(NOTEBOOK_NAME)}"
        " WHERE NOT EXISTS (SELECT 1 FROM notebooks);"
    )
    add_membership = (
        "INSERT INTO memberships (user_id, notebook_id)"
        f" VALUES ((SELECT id FROM users WHERE login_name = {sql_text(login_name)}),"
        " (SELECT min(id) FROM notebooks));"
    )
    return [add_user, add_notebook, add_membership]
