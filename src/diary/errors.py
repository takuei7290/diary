class DuplicateError(Exception):
    """同じものがもうあって、保存できなかった（UNIQUE に引っかかった）"""


class LoginFailedError(Exception):
    """ログインできなかった（ユーザーがいない・待たせ中・パスワードがちがう を区別しない）"""


class NotLoggedInError(Exception):
    """ログインしていない（Cookie がない・印が表にない・期限切れ）"""
