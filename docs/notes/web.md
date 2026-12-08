# Web のしくみのメモ

## 目次

- [HTML のフォームで値を送る](#html-のフォームで値を送る)
- [フレームワークとテンプレート（FastAPI・Jinja2）](#フレームワークとテンプレートfastapijinja2)
- [Web ページと API のちがい](#web-ページと-api-のちがい)
- [SPA とサーバーで HTML を作るやり方](#spa-とサーバーで-html-を作るやり方)
- [かかる時間で中身がばれる（タイミング攻撃）](#かかる時間で中身がばれるタイミング攻撃)
- [Cookie](#cookie)
- [ミドルウェア](#ミドルウェア)
- [セキュリティヘッダー](#セキュリティヘッダー)
- [パスワードの保存（ハッシュ・ソルト・ペッパー）](#パスワードの保存ハッシュソルトペッパー)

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
stored == computed  # ちがう所で止まる → 時間がゆれる
hmac.compare_digest(stored, computed)  # いつも最後まで比べる → 時間が同じ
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
response.set_cookie(
    "session",
    "abc123",
    max_age=30 * 24 * 3600,
    httponly=True,
    secure=True,
    samesite="lax",
)
```

```text
Set-Cookie: session=abc123; HttpOnly; Max-Age=2592000; Path=/; SameSite=lax; Secure
```

## ミドルウェア

**結論**: ミドルウェアは、アプリに来た送信と、アプリが返す返事が、**必ず通る係**。全部の URL に同じことをしたいとき（ヘッダーを付ける・Cookie を付ける・送り元を確かめる）に使う。

**理由**

- たとえ: 空港の出国ゲート。どの便（URL）に乗る人も必ず通るので、ここでスタンプを押せば押し忘れがない
- URL の関数ごとに書くと、URL が増えたときに書き忘れる

| 順番 | 動き |
|---|---|
| 1 | 送信がミドルウェアに入る（`request`）。ここで断ることもできる |
| 2 | `await call_next(request)` で、奥の URL の関数へ通す |
| 3 | URL の関数が返事を作り、ミドルウェアに戻ってくる（`response`） |
| 4 | ミドルウェアが返事に手を加えて（ヘッダーを足すなど）、外へ返す |

- ない URL（404）・移動（303）の返事も通る
- 予想外のエラー（500）の返事は通らない。エラーの係がミドルウェアより外側にいるため（fastapi 0.165.2 で確かめた）

**例**

```python
@app.middleware("http")
async def add_header(request, call_next):
    response = await call_next(request)  # 奥へ通して、返事をもらう
    response.headers["X-Example"] = "1"  # 返事にシールを貼る
    return response
```

## セキュリティヘッダー

**結論**: サーバーが返事のヘッダーに書いて、ブラウザに「このページはこう扱って」と頼む指示。荷物に貼る「ワレモノ注意・天地無用」のシールにあたる。守るのはブラウザなので、ブラウザ側で効く。

**理由**

- ヘッダーは、返事の本文（HTML）とは別に付く「封筒の表書き」。ふつうは `content-type`（中身の種類）などしか付いていない
- エスケープなどの守りをすり抜けられたときに、ブラウザ側でもう一度止めるため（二重・三重の守り）

| ヘッダー | 何をする（たとえ） | 止めるもの |
|---|---|---|
| `Content-Security-Policy`（CSP） | 「この家に入ってよい業者リスト」。自分のサイトの JavaScript・CSS だけを動かす | 仕込まれた `<script>` が動く（XSS）。ほかのサイトの枠（iframe）に入れられる |
| `Strict-Transport-Security`（HSTS） | 「この店には必ず正面玄関（HTTPS）から入って」とブラウザに覚えさせる | `http://`（暗号なし）で開いて、途中で中身やログインの印を見られる |
| `X-Content-Type-Options: nosniff` | 「ラベルどおりに扱って」 | テキストのファイルを、ブラウザが JavaScript とかんちがいして動かす |
| `Referrer-Policy` | どのページから来たかを、よそのサイトに教えない | よそのサイトへのリンクを開いたとき、URL（`/entries/3/edit` など）がもれる |

- HSTS は一度覚えさせると、ブラウザが長いあいだ（`max-age` の秒数）忘れない。localhost に覚えさせるとほかの開発で困るので、開発用では付けない
- HSTS が効くのは 2 回目から。はじめて開く 1 回目と、`http://` で届いた返事に書いた HSTS（途中で書きかえられているかもしれないので、ブラウザは無視する）は守れない
- CSP を付けると、HTML に直接書いた `<script>…</script>`・`onclick="…"`・`style="…"` も動かなくなる（仕込まれたものと見分けがつかないため）。JavaScript・CSS は別のファイルに分ける

防げる攻撃の例（どれも「エスケープなど 1 段目の守りがもれたとき」の保険）:

| 攻撃 | 何が起きるか | 止めるヘッダー |
|---|---|---|
| XSS | 本文に書かれた `<script>`・`<img onerror="…">` が、読んだ人のブラウザで動き、本人のふりをして日記を消すなど | CSP の `default-src 'self'`（HTML に直接書いた JavaScript を動かさない） |
| にせのフォーム | 本文に仕込まれた「もう一度パスワードを」というフォームから、よそのサイトへパスワードが送られる | CSP の `form-action 'self'` |
| クリックジャッキング | よそのサイトが透明な枠（iframe）にこのアプリを入れ、「当選！ここを押して」の下に「削除」ボタンを重ねる | CSP の `frame-ancestors 'none'`（`SameSite=Lax` の Cookie も枠の中には付かないので二重の守り） |
| ファイルのかんちがい | 上げたテキストのファイルを `<script src="…">` で読ませ、JavaScript として動かす（同じサイトのファイルなので CSP の `'self'` は通してしまう） | `X-Content-Type-Options: nosniff` |
| 行き先にアドレスがもれる | 本文のリンクからよそのサイトへ行くと、来た元が伝わる | `Referrer-Policy: same-origin`（今のブラウザは何もしなくてもドメインまでしか送らないが、ドメインも送らない） |
| 途中で盗み見 | カフェの Wi-Fi などで `http://` の 1 回目を横取りされ、にせのページに差しかえられる | HSTS（2 回目からはブラウザが最初から `https://` で開く） |

**例**

```text
content-type: text/html; charset=utf-8
content-security-policy: default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'
strict-transport-security: max-age=31536000
x-content-type-options: nosniff
referrer-policy: same-origin
```

## パスワードの保存（ハッシュ・ソルト・ペッパー）

**結論**: パスワードはそのまま保存せず、元に戻せない計算（ハッシュ）をわざと何万回もかけた結果を保存する。ログインのときは、入力されたパスワードで同じ計算をして、結果が同じかを比べる。

**理由**

- データベースが盗まれても、パスワードそのものはわからないようにするため
- たとえ: パスワードを何万回もこね（PBKDF2）、金庫の鍵で封をして（ペッパー）、ラベルを貼って（保存する形）しまう

| 部品 | 何をする | ないと困ること |
|---|---|---|
| ハッシュ（PBKDF2） | 元に戻せない計算を、わざと何万回もくり返す | 盗んだ人が、パスワードの候補を 1 秒に何億個も試せる。遅くすれば試せる数が減る |
| ソルト | 1 人ずつちがう、でたらめなバイトを混ぜる | 同じパスワードの人が同じハッシュになり、ばれる。よくあるパスワードの答えの一覧（レインボーテーブル）がそのまま使える |
| ペッパー | 全員共通の秘密の鍵で、最後に封をする（HMAC）。データベースとは別の場所に置く | データベースだけ盗まれたとき、候補を試せてしまう |
| 保存する形 | 方法・回数・ソルト・ハッシュを 1 つの文字にまとめる | あとで回数を増やしたとき、昔のハッシュを何回で確かめればいいかわからない |
| 比べ方（`hmac.compare_digest`） | どこがちがっても最後まで比べる | かかる時間で、何文字目まで合っているかを推測される（タイミング攻撃） |

- ソルトは秘密ではない（ハッシュの横にそのまま保存する）。ペッパーは秘密（データベースにもコードにも置かない）
- 同じパスワードでも、ソルトがちがうので、作るたびにちがう形になる

**例**

```python
stored = await hash_password("Hanako2026", pepper, pbkdf2)
# 'pbkdf2_sha256$100000$<ソルト 32 文字>$<ハッシュ 64 文字>'

await verify_password("Hanako2026", stored, pepper, pbkdf2)  # True
await verify_password("hanako2026", stored, pepper, pbkdf2)  # False
```
