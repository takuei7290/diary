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

LOGIN_NAME_CHARS = string.ascii_lowercase + string.digits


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
