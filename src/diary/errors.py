class DuplicateError(Exception):
    """同じものがもうあって、保存できなかった（UNIQUE に引っかかった）"""
