# テストスコア集計ツール（試作版）

CSVファイルから、生徒ごとの **平均点・最高点・最低点** を計算して表示します。
Windows / Mac の両方で使えます。

## 準備（最初の1回だけ）

1. [python.org](https://www.python.org/downloads/) から Python をダウンロードしてインストールします。
   - Windows：インストール画面の「Add python.exe to PATH」にチェックを入れてください。
   - Mac：Homebrew ではなく、python.org の公式インストーラーを使ってください（画面が表示されないことがあるため）。

## CSVファイルの作り方

1行目に見出しを入れ、2行目から1回のテストを1行で入力します。

```
名前,日付,科目,スコア
山田太郎,2024-09-01,数学,80
山田太郎,2024-09-01,英語,90
```

- Excelで「CSV」形式で保存すれば大丈夫です（UTF-8 / Shift_JIS のどちらでも読めます）。
- スコアが空の行や数字でない行は飛ばし、どの行を飛ばしたかを表示します。

## 使い方

`score_summary.py` をダブルクリックするか、次のコマンドで起動します。

- Windows：`py score_summary.py`
- Mac：`python3 score_summary.py`

1. 「① CSVファイルを選ぶ」でファイルを選びます
2. 「② 集計する」を押すと、結果が表に表示されます
3. 「③ CSVに保存」で結果を保存できます（初期の名前は「元の名前_集計結果.csv」です。元のファイルは書き換えません）

「平均点の高い順に並べる」にチェックを入れると、並び順が変わります。

## ターミナルで使う場合

```
python3 score_summary.py sample_scores.csv                 # 結果を表示
python3 score_summary.py sample_scores.csv -o 結果.csv     # 結果をCSVにも保存
python3 score_summary.py sample_scores.csv --sort          # 平均点の高い順
```
