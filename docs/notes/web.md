# Web のしくみのメモ

## 目次

- [HTML のフォームで値を送る](#html-のフォームで値を送る)
- [フレームワークとテンプレート（FastAPI・Jinja2）](#フレームワークとテンプレートfastapijinja2)
- [Web ページと API のちがい](#web-ページと-api-のちがい)
- [SPA とサーバーで HTML を作るやり方](#spa-とサーバーで-html-を作るやり方)
- [かかる時間で中身がばれる（タイミング攻撃）](#かかる時間で中身がばれるタイミング攻撃)
- [Cookie](#cookie)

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
- SPA（ブラウザの JavaScript が画面を作る）なら、サーバーは API になり、JSON を返す（[SPA とサーバーで HTML を作るやり方](#spa-とサーバーで-html-を作るやり方)）

**例**

```json
[{"body": "今日はカレー🍛", "created_at": "2026-12-06T19:42:46+09:00"}]
```

## SPA とサーバーで HTML を作るやり方

**結論**: SPA（シングルページアプリケーション）は、最初に 1 枚のページを読みこんだら、あとはページを読みこみ直さず、JavaScript が API からデータを取って画面を描きかえる作り方。サーバーで HTML を作るやり方は、画面を変えるたびにサーバーから完成したページをもらう。

**理由**

| | サーバーで HTML を作る | SPA |
|---|---|---|
| たとえ | 紙芝居。画面ごとに完成した紙をもらう | ホワイトボード。材料（データ）だけ取り寄せ、描き係（JavaScript）が描き直す |
| サーバーが返すもの | HTML | JSON（API） |
| 画面を組み立てる所 | サーバー（Jinja2 など） | ブラウザ（JavaScript） |
| よいところ | 書く量が少ない。テストもサーバー側だけで済む | 切りかえがなめらか。同じ API をスマホのアプリでも使える |
| 気になるところ | 画面を変えるたびにページ全体を読みこみ直す | JavaScript の量が多い。最初の読みこみが重くなりやすい。「戻る」や URL も自分で面倒を見る |

- 2 つを混ぜることもできる（土台はサーバーで作り、一部だけ JavaScript が API を呼んで描きかえる）

SPA の気になるところ、くわしく:

| 気になるところ | なぜそうなるか |
|---|---|
| JavaScript の量が多い | データを取る・組み立てる・読みこみ中やエラーの表示を、すべての画面で JavaScript が受けもつ |
| 最初の読みこみが重くなりやすい | 中身が空の HTML → JavaScript をダウンロードして動かす → API にデータを頼む → 組み立てる、の順なので、表示までに通信を 2 回以上待つ |
| 「戻る」や URL も自分で面倒を見る | ページを読みこみ直さないので、何もしないと URL が変わらず、「戻る」でアプリの外に出てしまう。`history.pushState` で URL を書きかえ、`popstate` で「戻る」に合わせて描き直す。サーバーは、どの URL にも同じ HTML を返す（ルーティング） |

**例**

```python
# サーバーで HTML を作る
return templates.TemplateResponse("calendar.html", {"days": days})

# SPA のサーバーはデータだけ返す
return {"days": ["2026-12-01", "2026-12-05"]}
```

```javascript
// SPA の画面側：データを取って組み立てる
const res = await fetch("/api/calendar?month=2026-12");
const data = await res.json();
for (const day of data.days) {
  const li = document.createElement("li");
  li.textContent = day; // < > もただの文字になる（XSS 対策）
  list.append(li);
}

// 画面を変えたら URL も書きかえる。「戻る」が押されたら描き直す
history.pushState({}, "", "/calendar?month=2026-11");
window.addEventListener("popstate", () => render(location.pathname));
```

## かかる時間で中身がばれる（タイミング攻撃）

**結論**: 返事の言葉を同じにしても、返すまでの時間がちがうと中身がばれる。ログインでは「どの場合も同じ重さの仕事をする」「比べるときは最後まで比べる」で防ぐ。

**理由**

| ばれること | 時間がちがう原因 | 防ぎ方 |
|---|---|---|
| ログイン名があるかどうか | ログイン名がないと、ハッシュを計算せずにすぐ返す | ログイン名がないとき・待たせ中も、にせのハッシュを 1 回計算する |
| ハッシュの何文字目まで合っているか | `==` はちがう文字が見つかった所で止まる | `hmac.compare_digest` で比べる（どこがちがっても最後まで比べる） |

- 1 回の差は通信のゆれに埋もれても、何十回も測って平均を取ると見分けられる

**例**

```python
stored == computed                      # ちがう所で止まる → 時間がゆれる
hmac.compare_digest(stored, computed)   # いつも最後まで比べる → 時間が同じ
```

## Cookie

**結論**: Cookie は、サーバーがブラウザに「持っていて」と渡す小さなメモ。ブラウザは、そのあとのリクエストのたびに自動でメモを付けて送る。ログインの印を持たせるのに使う。

**理由**

- HTTP は毎回その場かぎりのやりとりなので、サーバーは「さっきログインした人」を覚えていない。だからブラウザにメモを持たせる
- たとえ: レストランのクロークの番号札。札（Cookie）には番号だけ書き、コート（くわしい中身）はお店の奥（サーバー）に置く

| 順番 | 動き |
|---|---|
| 1 | サーバーが `Set-Cookie` ヘッダーでメモを渡す |
| 2 | ブラウザがメモを保存する |
| 3 | ブラウザが、そのあとのリクエストに `Cookie` ヘッダーで自動でメモを付ける（JavaScript はいらない） |

| 設定 | 意味 |
|---|---|
| `Max-Age` | 何秒持っておくか |
| `HttpOnly` | JavaScript から読めない（XSS で盗まれにくい） |
| `Secure` | HTTPS のときだけ送る |
| `SameSite=lax` | ほかのサイトからの送信には付けない（CSRF 対策） |
| `Path=/` | このサイトのどの URL にも送る |

**例**

```python
response.set_cookie("session", "abc123", max_age=30 * 24 * 3600,
                    httponly=True, secure=True, samesite="lax")
```

```text
Set-Cookie: session=abc123; HttpOnly; Max-Age=2592000; Path=/; SameSite=lax; Secure
```
