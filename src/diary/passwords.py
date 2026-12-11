import hashlib
import hmac
import secrets
import string

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 100_000
SALT_BYTES = 16
DIGEST_BYTES = 32
MIN_PASSWORD_LENGTH = 8


async def pbkdf2(password, salt, iterations):
    """手元版の PBKDF2-SHA256。32 バイトを返す。Workers 版は workers_parts.py"""
    return hashlib.pbkdf2_hmac("sha256", password, salt, iterations)


def apply_pepper(digest, pepper):
    """PBKDF2 の結果に、ペッパーを鍵にした HMAC-SHA256 をかける。32 バイトを返す"""
    return hmac.new(pepper.encode(), digest, hashlib.sha256).digest()


def format_hash(iterations, salt, digest):
    """保存する形 pbkdf2_sha256$回数$ソルト$ハッシュ にする。ソルトとハッシュは 16 進数"""
    return f"{ALGORITHM}${iterations}${salt.hex()}${digest.hex()}"


def parse_hash(stored):
    """保存した形を、回数・ソルト・ハッシュに分ける。壊れていたら ValueError"""
    algorithm, iterations, salt, digest = stored.split("$")
    if algorithm != ALGORITHM:
        raise ValueError(f"知らないハッシュの方法: {algorithm}")
    salt = bytes.fromhex(salt)
    digest = bytes.fromhex(digest)
    if len(salt) != SALT_BYTES or len(digest) != DIGEST_BYTES:
        raise ValueError("ソルトかハッシュの長さがちがう")
    return int(iterations), salt, digest


async def hash_password(password, pepper, pbkdf2_func):
    """パスワードから、保存する形のハッシュを作る。PBKDF2 の計算は引数で受け取る"""
    salt = secrets.token_bytes(SALT_BYTES)
    digest = await pbkdf2_func(password.encode(), salt, ITERATIONS)
    return format_hash(ITERATIONS, salt, apply_pepper(digest, pepper))


async def verify_password(password, stored, pepper, pbkdf2_func):
    """入力されたパスワードが、保存したハッシュと合うか。合えば True"""
    iterations, salt, expected = parse_hash(stored)
    digest = await pbkdf2_func(password.encode(), salt, iterations)
    return hmac.compare_digest(apply_pepper(digest, pepper), expected)


def password_problems(password, login_name):
    """パスワードのルールに合わない所を、メッセージのリストで返す。合っていれば空のリスト"""
    problems = []
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append(f"{MIN_PASSWORD_LENGTH}文字以上にしてください")
    if not any(c in string.ascii_uppercase for c in password):
        problems.append("大文字（A〜Z）を 1 つ以上入れてください")
    if not any(c in string.ascii_lowercase for c in password):
        problems.append("小文字（a〜z）を 1 つ以上入れてください")
    if not any(c in string.digits for c in password):
        problems.append("数字（0〜9）を 1 つ以上入れてください")
    if password.lower() == login_name.lower():
        problems.append(
            "ログイン名と同じにしないでください（大文字・小文字のちがいだけでもだめです）"
        )
    return problems
