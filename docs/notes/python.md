# Python のメモ

## 目次

- [モジュールとパッケージ](#モジュールとパッケージ)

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
