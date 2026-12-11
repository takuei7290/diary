"""日本時間の決まりと、今の時刻・保存する形（YYYY-MM-DDTHH:MM:SS+09:00）"""

from datetime import datetime, timedelta, timezone

# 日本には夏時間がないので +9 時間で固定。Workers では ZoneInfo("Asia/Tokyo") が使えない
JST = timezone(timedelta(hours=9))


def now():
    """今の日本時間を datetime で返す"""
    return datetime.now(JST)


def to_text(dt):
    """日時を、保存する形 YYYY-MM-DDTHH:MM:SS+09:00 の文字列にする"""
    return dt.astimezone(JST).isoformat(timespec="seconds")
