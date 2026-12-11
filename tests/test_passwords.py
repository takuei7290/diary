"""passwords.py: ハッシュの計算・保存する形・作る・比べる・パスワードのルール。"""

import pytest

from diary.passwords import (
    ITERATIONS,
    apply_pepper,
    format_hash,
    hash_password,
    parse_hash,
    password_problems,
    pbkdf2,
    verify_password,
)

PEPPER = "test-pepper"
PASSWORD = "はなこ😊2026"
LOGIN_NAME = "hanako2026"
SALT = bytes(range(16))
DIGEST = bytes(range(32))

# 決まった入力（PASSWORD・SALT・100,000 回・PEPPER）で作った、保存する形の答え。
# Workers 版の PBKDF2 でも、この形で True になれば、手元と Workers で計算がそろっている
KNOWN_STORED = (
    "pbkdf2_sha256$100000$000102030405060708090a0b0c0d0e0f"
    "$165efe7c5112f2b21b06af935a76e067e6998dc5a687ad8636155d233f75080d"
)


# --- pbkdf2・apply_pepper: 公開されている答え（テストベクトル）と同じか ---


async def test_pbkdf2_matches_rfc7914_vector_1():
    digest = await pbkdf2(b"passwd", b"salt", 1)

    # RFC 7914 の答え（64 バイト）の前半 32 バイト
    assert digest.hex() == (
        "55ac046e56e3089fec1691c22544b605f94185216dde0465e68b9d57c20dacbc"
    )


async def test_pbkdf2_matches_rfc7914_vector_2():
    digest = await pbkdf2(b"Password", b"NaCl", 80000)

    assert digest.hex() == (
        "4ddcd8f60b98be21830cee5ef22701f9641a4418d04c0414aeff08876b34ab56"
    )


def test_apply_pepper_uses_pepper_as_key():
    # HMAC-SHA256(鍵 "key", 中身 "The quick brown fox …") のよく知られた答え。
    # 鍵と中身を逆にすると、ちがう値になる
    digest = apply_pepper(b"The quick brown fox jumps over the lazy dog", "key")

    assert digest.hex() == (
        "f7bc83f430538424b13298e6aa6fb143ef4d59a14946175997479dbc2d1a3cd8"
    )


# --- format_hash・parse_hash: 保存する形 ---


def test_format_hash_writes_salt_and_digest_as_hex():
    stored = format_hash(ITERATIONS, SALT, DIGEST)

    assert stored == (
        "pbkdf2_sha256$100000$000102030405060708090a0b0c0d0e0f"
        "$000102030405060708090a0b0c0d0e0f101112131415161718191a1b1c1d1e1f"
    )


def test_parse_hash_returns_what_format_hash_wrote():
    stored = format_hash(1000, SALT, DIGEST)

    assert parse_hash(stored) == (1000, SALT, DIGEST)


@pytest.mark.parametrize(
    "stored",
    [
        pytest.param(
            "pbkdf2_sha512$100000$" + "00" * 16 + "$" + "00" * 32,
            id="unknown-algorithm",
        ),
        pytest.param("pbkdf2_sha256$100000$" + "00" * 16, id="too-few-parts"),
        pytest.param("pbkdf2_sha256$100000$$", id="empty-salt-and-digest"),
        pytest.param(
            "pbkdf2_sha256$100000$" + "00" * 15 + "$" + "00" * 32, id="short-salt"
        ),
        pytest.param(
            "pbkdf2_sha256$100000$" + "00" * 16 + "$" + "00" * 31, id="short-digest"
        ),
        pytest.param(
            "pbkdf2_sha256$100000$" + "zz" * 16 + "$" + "00" * 32, id="not-hex"
        ),
        pytest.param(
            "pbkdf2_sha256$abc$" + "00" * 16 + "$" + "00" * 32,
            id="iterations-not-number",
        ),
        pytest.param("", id="empty"),
    ],
)
def test_parse_hash_rejects_broken_hash(stored):
    with pytest.raises(ValueError):
        parse_hash(stored)


# --- hash_password・verify_password: 作る・比べる ---


async def test_verify_password_accepts_known_hash():
    assert await verify_password(PASSWORD, KNOWN_STORED, PEPPER, pbkdf2)


async def test_verify_password_rejects_wrong_password():
    assert not await verify_password("はなこ😊2027", KNOWN_STORED, PEPPER, pbkdf2)


async def test_verify_password_rejects_wrong_pepper():
    assert not await verify_password(PASSWORD, KNOWN_STORED, "other", pbkdf2)


async def test_verify_password_uses_stored_iterations():
    # 昔の回数（1,000 回）で作ったハッシュも、その回数で確かめられる
    digest = await pbkdf2(PASSWORD.encode(), SALT, 1000)
    stored = format_hash(1000, SALT, apply_pepper(digest, PEPPER))

    assert await verify_password(PASSWORD, stored, PEPPER, pbkdf2)


async def test_hash_password_can_be_verified():
    stored = await hash_password(PASSWORD, PEPPER, pbkdf2)

    assert await verify_password(PASSWORD, stored, PEPPER, pbkdf2)


async def test_hash_password_uses_current_iterations():
    stored = await hash_password(PASSWORD, PEPPER, pbkdf2)

    iterations, salt, digest = parse_hash(stored)
    assert iterations == ITERATIONS
    assert len(salt) == 16
    assert len(digest) == 32


async def test_hash_password_uses_new_salt_each_time():
    first = await hash_password(PASSWORD, PEPPER, pbkdf2)
    second = await hash_password(PASSWORD, PEPPER, pbkdf2)

    assert first != second


async def test_hash_and_verify_use_given_pbkdf2_func():
    calls = []

    async def fake_pbkdf2(password, salt, iterations):
        calls.append((password, iterations))
        return bytes(32)

    stored = await hash_password(PASSWORD, PEPPER, fake_pbkdf2)
    await verify_password(PASSWORD, stored, PEPPER, fake_pbkdf2)

    assert calls == [(PASSWORD.encode(), ITERATIONS)] * 2


# --- password_problems: パスワードのルール ---


@pytest.mark.parametrize(
    "password",
    [
        pytest.param("Abcdef12", id="exactly-8"),
        pytest.param("はなこ😊Ab12", id="japanese-and-emoji"),
        pytest.param("Hanako2026x", id="contains-login-name"),
    ],
)
def test_password_problems_accepts_good_password(password):
    assert password_problems(password, LOGIN_NAME) == []


@pytest.mark.parametrize(
    ("password", "word"),
    [
        pytest.param("Abcde12", "8文字以上", id="7-chars"),
        pytest.param("abcdef12", "大文字", id="no-upper"),
        pytest.param("ABCDEF12", "小文字", id="no-lower"),
        pytest.param("Abcdefgh", "数字", id="no-digit"),
        pytest.param("Hanako2026", "ログイン名", id="same-as-login-name-but-case"),
    ],
)
def test_password_problems_reports_one_broken_rule(password, word):
    problems = password_problems(password, LOGIN_NAME)

    assert len(problems) == 1
    assert word in problems[0]


def test_password_problems_reports_all_broken_rules_at_once():
    problems = password_problems("ab", LOGIN_NAME)

    assert len(problems) == 3
    assert "8文字以上" in problems[0]
    assert "大文字" in problems[1]
    assert "数字" in problems[2]


def test_password_problems_counts_only_ascii_letters_and_digits():
    # 全角の Ａ・ｂ・１ は、大文字・小文字・数字と数えない
    problems = password_problems("Ａｂｃｄｅｆ１２", LOGIN_NAME)

    assert len(problems) == 3
    assert "大文字" in problems[0]
    assert "小文字" in problems[1]
    assert "数字" in problems[2]
