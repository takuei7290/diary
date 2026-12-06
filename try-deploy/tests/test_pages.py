from pages import render_memos_page


def test_body_is_escaped():
    rows = [{"body": "<b>test</b>", "created_at": "2026-12-06T18:00:00+09:00"}]
    html = render_memos_page(rows)
    assert "&lt;b&gt;test&lt;/b&gt;" in html  # エスケープされた形が入っている
    assert "<b>test</b>" not in html  # そのままの形は入っていない


def test_no_items_when_no_memos():
    html = render_memos_page([])  # 0 件
    assert "<li>" not in html
