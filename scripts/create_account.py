"""アカウントを作るコマンド。ユーザー・ノート・メンバーを D1 に書く

使い方（ルートで）:
    uv run --locked python scripts/create_account.py <ログイン名> <表示名>          # 手元の D1
    uv run --locked python scripts/create_account.py --remote <ログイン名> <表示名> # 本番の D1
"""

import argparse
import asyncio
import getpass
import string
import sys
from pathlib import Path

# scripts/ から src/diary を import できるように、src/ を探す場所に足す
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from d1 import ROOT, D1Error, run_sql, sql_text
from diary import clock
from diary.errors import DuplicateError
from diary.passwords import hash_password, password_problems, pbkdf2

LOGIN_NAME_CHARS = string.ascii_lowercase + string.digits
NOTEBOOK_NAME = "ふたりの日記"
DEV_VARS = ROOT / ".dev.vars"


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


def parse_args(argv):
    """コマンドの後ろに書いたもの（argv）を、ログイン名・表示名・remote に読み分ける"""
    parser = argparse.ArgumentParser(
        description="アカウントを作る（ユーザー・ノート・メンバーを D1 に書く）"
    )
    parser.add_argument("login_name", help="ログイン名（小文字の英数字）")
    parser.add_argument("display_name", help="表示名")
    parser.add_argument(
        "--remote",
        action="store_true",
        help="本番の D1 に書く（付けなければ手元の D1）",
    )
    return parser.parse_args(argv)


def local_pepper(path):
    """手元の .dev.vars（path）から PEPPER の値を返す。ファイルや行がなければ空の文字列"""
    if not path.exists():
        return ""
    for line in path.read_text(encoding="utf-8").splitlines():
        name, _, value = line.partition("=")
        if name.strip() == "PEPPER":
            return value.strip()
    return ""


def main(argv):
    """コマンドの本体。成功したら 0、止めたら 1 を返す"""
    args = parse_args(argv)

    problems = name_problems(args.login_name, args.display_name)
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1

    if args.remote:
        pepper = getpass.getpass("本番のペッパー（パスワード管理アプリから貼る）: ")
    else:
        pepper = local_pepper(DEV_VARS)
    if not pepper:
        print(
            "ペッパーがありません（手元は .dev.vars の PEPPER を確かめる）",
            file=sys.stderr,
        )
        return 1

    password = getpass.getpass("パスワード: ")
    if password != getpass.getpass("もう一度パスワード: "):
        print("2 回のパスワードがちがいます", file=sys.stderr)
        return 1

    problems = password_problems(password, args.login_name)
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        return 1

    password_hash = asyncio.run(hash_password(password, pepper, pbkdf2))
    now = clock.to_text(clock.now())
    statements = account_statements(
        args.login_name, args.display_name, password_hash, now
    )
    try:
        run_sql("\n".join(statements), args.remote)
    except DuplicateError:
        print(f"ログイン名 {args.login_name} はもう使われています", file=sys.stderr)
        return 1
    except D1Error as error:
        print("D1 に書けませんでした:", file=sys.stderr)
        print(error, file=sys.stderr)
        return 1

    where = "本番" if args.remote else "手元"
    print(f"{where}の D1 に {args.login_name}（{args.display_name}）を作りました")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
