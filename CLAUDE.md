# CLAUDE.md

2 人で使う交換日記の Web アプリ（PWA）を作りながら、Web 開発・設計・実務の進め方（Issue → PR → CI）を学ぶプロジェクト。

- 環境: uv、Python 3.14、pytest、ruff
- チェック（CI と同じ）: `uv run pytest` / `uv run ruff check .` / `uv run ruff format --check .`
- 要件: [README.md](README.md) を参照
- 設計: [docs/design.md](docs/design.md) を参照。今どの Step かは「実装計画」の表で確かめる
- 教え方・git の進め方は `../CLAUDE.md`（practice 共通ルール）に従う

## 共通ルールとちがうところ

- ブランチ名・コミットメッセージ・PR のタイトルと本文・git のコマンドは、穴埋めにせず、最初から完成形で出す（打つのはユーザー）
- main は保護している（PR 必須・CI 必須）。ドキュメントだけの変更も main 直にせず、`docs/` ブランチを切って PR でマージする
- 機能に関係するドキュメント（design.md など）の更新は、その機能の PR に一緒に入れる
- テストコードは Claude が書く（機能のコードは今までどおりユーザーが書く）。Claude はテストごとに「何を確かめているか」を表で説明する。ユーザーはテストをレビューし（抜けがないか）、わざと壊して失敗することを確かめる

## 質問メモの追記先

| 質問の種類 | 追記先 |
|---|---|
| Python の文法・pytest（クラス、型ヒント、fixture など） | [docs/notes/python.md](docs/notes/python.md) |
| Web のしくみ（HTTP、Cookie、PWA、XSS・CSRF、公開先など） | [docs/notes/web.md](docs/notes/web.md) |
| データベース（SQL、表、インデックス、マイグレーションなど） | [docs/notes/database.md](docs/notes/database.md) |

- ファイルがまだなければ、最初のメモを書くときに作る
- フレームワーク（Web アプリを作る道具）が決まったら、その分のメモを足すか、この表を見直す
