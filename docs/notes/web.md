# Web のしくみのメモ

## 目次

- [HTML のフォームで値を送る](#html-のフォームで値を送る)
- [フレームワークとテンプレート（FastAPI・Jinja2）](#フレームワークとテンプレートfastapijinja2)
- [Web ページと API のちがい](#web-ページと-api-のちがい)

## HTML のフォームで値を送る

**結論**: `<form method="post">` の中の入力欄の `name` が、送るときのラベルになる。サーバー側は同じ方法・同じラベルで受け取る。

**理由**

| 部分 | 意味 |
|---|---|
| `<form method="post">` | 送る方法。データを変える送信は POST（GET は見るだけ） |
| `<textarea name="body">` | 入力欄。`name` が送るときのラベル |
| `<button>` | 押すと送る |

- ボタンを押すと、ブラウザは `body=書いた中身` の形にして送る
- HTML の `method`・`name` と、サーバーで比べる方法・取り出すラベルがずれると届かない

**例**

```html
<form method="post">
<textarea name="body"></textarea>
<button>保存</button>
</form>
```

```python
if request.method == "POST":  # method とそろえる
    form = await request.form_data()
    body = form.get("body")  # name とそろえる
```

## フレームワークとテンプレート（FastAPI・Jinja2）

**結論**: FastAPI は「URL ごとにどの関数を呼ぶか」の振り分けやフォームの受け取りをしてくれるフレームワーク。Jinja2 は HTML をファイルに分け、穴にデータを入れて HTML を作るテンプレートの道具。どちらもなくても作れるが、あると整理しやすく安全。

**理由**

| 自分でやると | FastAPI だと |
|---|---|
| `if` で URL と方法（GET・POST）を見分ける | `@app.get("/…")`・`@app.post("/…")` と書くだけ |
| フォームを開けて値を取り出す | 関数の引数に `body: str = Form(...)` と書くだけ |
| URL の中の番号を切り出す | `@app.get("/entries/{entry_id}/edit")` と書くだけ |

| Jinja2 の書き方 | 意味 |
|---|---|
| `{{ … }}` | ここに値を入れる。`autoescape=True` なら自動でエスケープされる |
| `{% for … %}` 〜 `{% endfor %}` | くり返す |

**例**

```python
@app.post("/")
async def add(body: str = Form(...)):
    return RedirectResponse("/", status_code=303)
```

```html
<ul>
{% for row in rows %}
  <li>{{ row.body }}</li>
{% endfor %}
</ul>
```

## Web ページと API のちがい

**結論**: Web ページは人が見るための HTML を返す。API はプログラムが使うためのデータ（JSON など）を返す。FastAPI は API づくりが得意な道具だが、HTML も返せる。

**理由**

| | 返すもの | 受け取って使うのは |
|---|---|---|
| Web ページ | HTML（見た目つきの完成品） | 人（ブラウザが表示する） |
| API | JSON など（データだけ） | プログラム（JavaScript など） |

- サーバーで HTML を作るやり方なら、サーバーは Web ページを返す
- SPA（ブラウザの JavaScript が画面を作る）なら、サーバーは API になり、JSON を返す

**例**

```json
[{"body": "今日はカレー🍛", "created_at": "2026-12-06T19:42:46+09:00"}]
```
