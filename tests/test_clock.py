"""clock.py: 日本時間の決まりと、今の時刻・保存する形。"""

from datetime import UTC, datetime, timedelta

from diary import clock

ADD_USER = (
    "INSERT INTO users (login_name, display_name, password_hash, locked_until)"
    " VALUES ('hanako', '花子', 'hash', ?)"
)


def test_jst_is_nine_hours_ahead_of_utc():
    assert clock.JST.utcoffset(None) == timedelta(hours=9)


def test_now_returns_current_time_in_jst():
    before = datetime.now(UTC)
    now = clock.now()
    after = datetime.now(UTC)

    assert now.utcoffset() == timedelta(hours=9)
    assert before <= now <= after


def test_to_text_writes_seconds_and_offset():
    dt = datetime(2026, 12, 11, 8, 0, 5, tzinfo=clock.JST)

    assert clock.to_text(dt) == "2026-12-11T08:00:05+09:00"


def test_to_text_drops_microseconds():
    # isoformat() だけだとマイクロ秒が付き、表の CHECK で断られる
    dt = datetime(2026, 12, 11, 8, 0, 5, 123456, tzinfo=clock.JST)

    assert clock.to_text(dt) == "2026-12-11T08:00:05+09:00"


def test_to_text_converts_other_timezone_to_jst():
    # UTC の 12/10 23:30 は、日本時間では 12/11 8:30（日付も変わる）
    dt = datetime(2026, 12, 10, 23, 30, tzinfo=UTC)

    assert clock.to_text(dt) == "2026-12-11T08:30:00+09:00"


async def test_to_text_of_now_is_accepted_by_table_check(db):
    # 表の CHECK（日時の形）に通る
    await db.run(ADD_USER, (clock.to_text(clock.now()),))

    assert await db.first("SELECT count(*) AS n FROM users") == {"n": 1}
