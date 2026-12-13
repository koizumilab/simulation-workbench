# 物性値 CSV（全種別共通）

物性値は exp 横断で共有する出典付き表 `<workspace>/properties/<system>.csv`（雛形 `templates/properties.csv`）に置く。exp の `metadata.yaml` からは行 ID で参照する。取得は `collect-properties`、採用は `define-system`。

## 列

| 列 | 内容 |
|---|---|
| `id` | `<system>__<property_name>__<連番>`（例 `Al-10Si__liquidus_temperature__001`）。一意 |
| `property_name` | 種別 schema（`references/type/schema.json`）の `property_names` の語彙。語彙外は許容するが `note` に「新規名」と書き `candidate` のまま（承認時に語彙へ入れるか決める） |
| `value` `unit` | SI に正規化した値と単位。原値・原単位は `note` |
| `T_range` | 適用温度範囲（例 `600-900 K`）。空可 |
| `composition` | 組成条件。空可 |
| `method` | 測定・計算手法 |
| `source` | DOI または URL |
| `locator` | 表・図・頁 |
| `status` | `candidate`（抽出直後）\| `verified`（ユーザー承認）\| `rejected`（却下。理由は `note`） |
| `note` | 原値・原単位、新規名、却下理由、不確かさ |

## 取得ルール
- 取得対象は **オープンアクセス論文とユーザー提供 PDF のみ**。有料論文は本文を取得せず、DOI とメタデータだけ記録してユーザーに PDF を依頼する。
- PDF 本文を再配布しない（CSV には値・出典・箇所のみ）。
- 抽出値は `candidate`。単位・温度条件・測定法をユーザーに提示し、承認されたものだけ `verified`（人が決める事項）。
- 単位・温度条件が確認できない値は採用しない。

## exp からの参照（`metadata.yaml: system`）
| キー | 内容 |
|---|---|
| `properties_required` | 物性値が必要か（bool、既定 true）。`design-aim` がユーザーに確認して記録 |
| `properties_waiver_reason` | `properties_required: false` の理由（必須。空は FAIL） |
| `properties_file` | CSV のパス（ワークスペース相対または絶対） |
| `property_refs` | `{パラメータ名: 行 id}`。参照先は `verified` |
| `assumptions` | `{パラメータ名: 理由}`。CSV に無く仮定した値 |

同じ property_name が複数あれば採用理由を判断ログに書く。行間の差は不確かさの候補。

`properties_required: false`（DFT の収束試験など物性を使わない exp）は `collect-properties` 不要。`property_refs`・`assumptions` は空でよく、`simprops.py check` は PASS（n/a、要約に理由）を返す。true で両方空なら UNKNOWN（error）。

## 検査
design ゲートの `core.system.property_traced`（`scripts/simprops.py check <exp_dir>`）: `property_refs` の全 id が CSV に存在し `verified`、`assumptions` の各項目に理由がある。CSV の id 重複は FAIL（後勝ちにしない）。CSV は BOM 付き UTF-8 も読める。`define-system` が先に実行し、design ゲートで再検査される。語彙外の property_name は 2 行目以降に WARN 相当を出す（fail にしない。schema に `property_names` が無ければ省略）。
