---
name: collect-properties
description: Phase Field（フェーズフィールド法）シミュレーションに必要な物性値を文献から集め、出典付きの物性値 CSV（properties/<system>.csv）に候補として記録し、ユーザーの承認で verified にする。物性値・材料パラメータの出典を探す/確認するとき、system を埋める前に使う。
---

# collect-properties（system）

> 相対パスはこの SKILL.md のあるディレクトリ基準。コマンド実行時は絶対パスに直す。

`system.properties_required: false` の exp では使わない（`define-system` へ直行）。

## 読むもの
- `../../references/core/properties.md`, `../../references/core/units.md`, `../../references/core/conventions.md`
- `../../references/type/properties.md`（この種別で必要な物性）, `../../references/type/schema.json`（`property_names` 語彙）
- `../../templates/properties.csv`

## 手順
1. **必要物性の洗い出し**: `type/properties.md` と `aim`（QoI・`design-aim` で決めた問い）から、必要な property_name・温度範囲・組成を列挙する。
2. **既存 CSV の確認**: `<workspace>/properties/<system>.csv` があれば読み、verified で足りる物性は再取得しない。無ければ `../../templates/properties.csv` から作る。
3. **文献探索・取得**: 利用可能な検索・取得手段を使う。取得対象はオープンアクセス論文とユーザー提供 PDF のみ（`properties.md`「取得ルール」）。有料論文は本文を取得せず、DOI とメタデータだけ記録してユーザーに PDF を依頼する。
4. **値の抽出と SI 正規化**: 値・単位・温度条件・組成・測定法・出典（DOI/URL）・箇所（表・図・頁）を抜き出し、value/unit を SI に直す。原値・原単位は `note` に残す。
5. **CSV へ追記**: 行 ID は `<system>__<property_name>__<連番>`。`status: candidate`。語彙外の property_name は `note` に「新規名」と書き candidate のまま。
6. **承認**: 候補表（値・単位・温度条件・測定法・出典）をユーザーに 1 回にまとめて提示し、verified / rejected を決めてもらう。承認された行だけ `verified`、却下は `rejected`（理由を `note`）。
7. **記録**: 判断ログに、採否・不足している物性・ユーザーへ依頼した PDF を追記。

## 禁止
- 未確認の値を `verified` にする（status を変えられるのはユーザー承認後のみ）。
- 有料論文の本文取得、PDF 本文の再配布・CSV への転載（値と出典のみ）。
- 単位・温度条件が確認できない値の採用。

## 完了
必要物性が verified で揃ったら `define-system` へ。足りない物性は assumptions にするか、追加文献を依頼するかをユーザーに確認する。
