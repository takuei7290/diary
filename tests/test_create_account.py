"""scripts/create_account.py: アカウントを作るコマンド。"""

import pytest

from create_account import name_problems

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
