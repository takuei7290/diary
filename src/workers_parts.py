"""Workers でしか動かない部品（Web Crypto の PBKDF2・D1 の変換プラグ）。entry.py が app.state に入れる"""

from js import Object, crypto
from pyodide.ffi import to_js


async def pbkdf2(password, salt, iterations):
    """Web Crypto 版の PBKDF2-SHA256。32 バイトを返す。手元版は passwords.pbkdf2"""
    key = await crypto.subtle.importKey(
        "raw", to_js(password), "PBKDF2", False, to_js(["deriveBits"])
    )
    params = to_js(
        {
            "name": "PBKDF2",
            "hash": "SHA-256",
            "salt": to_js(salt),
            "iterations": iterations,
        },
        dict_converter=Object.fromEntries,
    )
    bits = await crypto.subtle.deriveBits(params, key, 256)
    return bytes(bits.to_py())
