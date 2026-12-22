# 日本の祝日カレンダー

内閣府の [syukujitsu.csv](https://www8.cao.go.jp/chosei/shukujitsu/syukujitsu.csv) を毎日確認し、iCalendar 形式の `syukujitsu.ics` とカレンダーのページを GitHub Pages で公開します。

## 初期設定

1. このフォルダの中身を、公開リポジトリの `main` ブランチに置く（`.github` などの隠しファイルも含める）
2. Settings → Pages → Build and deployment の Source を **GitHub Actions** にする
3. Actions タブで「祝日カレンダーの更新」を選び、Run workflow で実行する

## 公開URL

- ページ: `https://ユーザー名.github.io/リポジトリ名/`
- カレンダー: `https://ユーザー名.github.io/リポジトリ名/syukujitsu.ics`

## ファイル

| ファイル | 内容 |
|---|---|
| `syukujitsu2ics.py` | CSV を取得して `syukujitsu.ics` と `result.txt` を作る |
| `build_site.py` | `syukujitsu.ics` から `public/` を作る |
| `templates/` | ページのテンプレート（`index.html` と `style.css`） |
| `syukujitsu.ics` | 祝日データ（自動生成） |
| `result.txt` | 最後の実行日時と結果（自動生成） |
| `public/` | 公開するコンテンツ（自動生成、コミットしない） |

## 手元で試す

```bash
pip install -r requirements.txt
python3 syukujitsu2ics.py
python3 build_site.py
```

CSV が同じままスクリプトだけを直した場合は、`syukujitsu.ics` を削除してから実行すると作り直します。
