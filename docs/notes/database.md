# データベースのメモ

## 目次

- [表を作る（CREATE TABLE）](#表を作るcreate-table)
- [NULL と空の文字列のちがい](#null-と空の文字列のちがい)

## 表を作る（CREATE TABLE）

**結論**: `CREATE TABLE 表の名前 ( 欄の名前 型 決まりごと, ... );` で表を作る。Excel で新しいシートを作り、1 行目に見出しを書く作業にあたる。

**理由・決まり**

| 部分 | 意味 |
|---|---|
| `( ... )` | かっこの中に欄を 1 つずつ書く |
| `,` | 欄と欄の区切り。最後の欄の後ろには付けない（付けるとエラー） |
| `;` | 頼みごとの終わり |
| `INTEGER` | 型：整数 |
| `TEXT` | 型：文字列。日本語・絵文字も入る。SQLite（D1）には日時の専用の型がないので、日時も文字で入れる |
| `PRIMARY KEY` | 主キー。`INTEGER PRIMARY KEY` にすると、何も入れなくても自動で 1, 2, 3… と番号が付く |
| `NOT NULL` | 空にできない。空のまま入れると `NOT NULL constraint failed` で断られる |

**例**

```sql
CREATE TABLE books (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    bought_at TEXT NOT NULL
);
```

- `id` を入れずに行を足すと、自動で 1, 2 が付く
- `bought_at` を入れずに行を足すと、エラーで断られる

## NULL と空の文字列のちがい

**結論**: `NOT NULL` は「値がない（`NULL`）」を断るだけで、空の文字列（`''`）は通してしまう。空の文字列も断りたいときは `CHECK` を付ける。

**理由**

| 値 | 意味 | `NOT NULL` で止まる？ |
|---|---|---|
| `NULL` | 値がない | 止まる |
| `''` | 長さ 0 の文字が入っている | 止まらない |

- フォームの入力欄を空のまま送ると、`''` が届く。なので `NOT NULL` だけでは空のメモが保存される
- 本当の守りはサーバーのプログラムで確かめること。`CHECK` はプログラムにバグがあったときの最後の守り

**例**

```sql
CREATE TABLE t (
    body TEXT NOT NULL CHECK (body <> '')
);
```

- `''` を入れると `CHECK constraint failed`、`NULL` を入れると `NOT NULL constraint failed` で断られる
