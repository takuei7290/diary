import hashlib
import hmac
import secrets

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 100_000
SALT_BYTES = 16
DIGEST_BYTES = 32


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
