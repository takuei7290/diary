# Python のメモ

## 目次

- [モジュールとパッケージ](#モジュールとパッケージ)
- [同じメソッドを持てば差しかえられる（ダックタイピング）](#同じメソッドを持てば差しかえられるダックタイピング)

## モジュールとパッケージ

**結論**: Python では、`.py` のファイル 1 つが「モジュール」、モジュールを入れたフォルダが「パッケージ（包み）」。ほかのファイルの関数は `import` で呼ぶ。

**理由**

| 言葉 | 中身 | 例 |
|---|---|---|
| モジュール | `.py` のファイル 1 つ | `src/diary/entries.py` |
| パッケージ | モジュールを入れたフォルダ | `src/diary/` |
| `import` | ほかのモジュールの関数などを使えるようにする | `from diary.entries import check_body` |

- 1 つのファイルに全部書くと長くなり、どこに何があるかわからなくなる。役目ごとにファイルを分けると、読む・直す・テストする範囲がせまくなる
- パッケージの名前を付けて import すると（`diary.calendar`）、Python に元からあるモジュール（`calendar`）と名前がぶつからない

**例**

```python
# src/diary/entries.py
def check_body(body: str) -> bool:
    return 1 <= len(body) <= 5000
```

```python
# src/diary/pages.py
from diary.entries import check_body  # diary パッケージの entries モジュールから呼ぶ

if not check_body(body):
    ...
```

## 同じメソッドを持てば差しかえられる（ダックタイピング）

**結論**: Python では、「この形のメソッドを持つこと」という約束をコードで宣言しなくても、同じ名前・同じ引数・同じ形の返り値のメソッドを持っていれば、どちらのオブジェクトでも同じように使える。

**理由**

- 「アヒルのように歩いて鳴くなら、それはアヒルだ」という言い回しから来た名前
- このアプリでは、データベースの窓口（`all`・`first`・`run`・`batch`）を自分たちで決め、テスト用の `SqliteDB` と本番用の `D1DB` の両方に同じメソッドを持たせている。`db.py` は相手がどちらかを知らないので、1 文字も変えずに両方で動く
- 差しかえる側は、名前・引数・返り値の形を必ずそろえる。1 つでもずれると、テストでは通るのに本番で動かない

| | `SqliteDB`（テスト） | `D1DB`（本番） |
|---|---|---|
| 中で使う道具 | `sqlite3` | D1 |
| `await db.first(sql, 値)` | 行の `dict` か `None` | 行の `dict` か `None` |

**例**

```python
async def find_user_by_login_name(db, login_name):
    # db が SqliteDB でも D1DB でも、first を持っていれば動く
    return await db.first("SELECT ... WHERE login_name = ?", (login_name,))
```
