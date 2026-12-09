# 失敗の型（failure）

verdict=`fail` の run は、原因を層で分解し `job.yaml: runs[].failure` に記録する。上流の層から順に否定する（scheduler → resource → software → input → numerical → physical）。どれにも当てはまらなければ `unknown`。上の層が当てはまれば下の層の症状は二次的。

## 記録書式

`failure: {category, subcategory, detail, evidence, action}`

| キー | 内容 |
|---|---|
| `category` | 必須。下表の値（集合外・欠落は `validate` が ERROR） |
| `subcategory` | 下表の値。無ければ null（集合外は WARN） |
| `detail` | 症状 → 原因の仮説（1 文）。確信が無ければ「要確認」を付す |
| `evidence` | ファイル:行・Exit_status など再確認できる根拠（空は WARN） |
| `action` | 下表の action |

- V0 を含め `fail` の run は `failure` を 1 つ持つ（最も上流の層）。`diagnosis` は人向けの経緯（症状 → 原因 → 確認 → 対処）。
- スクリプトは `simcheck.Failure` で出力し、`simcheck.DEFAULT_ACTION` の既定を証拠に応じて上書きしてよい。人が action を書き換えてよい（理由は diagnosis と判断ログ）。

## 層と category

| 層 | category | subcategory | 既定 action |
|---|---|---|---|
| 1 | `scheduler` | `launch` / `node` / `terminated` | `rerun` / `rerun` / `report` |
| 2 | `resource` | `timeout` | `extend` |
| | | `memory` / `disk` / `other` | `fix-resources` |
| | | `license` | `rerun` |
| 3 | `software` | `crash` / `mpi_abort` / `other` | `report` |
| | | `missing_executable` | `fix-input` |
| 4 | `input` | `missing_file` / `syntax` / `parameter` | `fix-input` |
| 5 | `numerical` | `divergence` / `instability` / `nan` | `fix-input`（離散化起因なら `redesign`） |
| | | `nonconvergence` | `fix-input`。上限到達だけで状態が健全なら `extend` |
| 6 | `physical` | `conservation`（V5 fail: 保存則違反） | `redesign` |
| | | `nonphysical`（V5/V6 fail） | `redesign` |
| 7 | `unknown` | — | `report` |

判別の証拠は Exit_status・`pbs.log`（scheduler/resource）→ アプリのログ（software/input）→ 数値の履歴（numerical）→ 保存量・参照値（physical）の順に見る。Exit_status 0 でもアプリが失敗していることがある（V0 で確認）。同じ category で fix を 2 回繰り返して直らなければ `redesign` か `report`。

## action と phase 遷移（`phases.md`）

| action | 意味 | 遷移 | 新 run の reason |
|---|---|---|---|
| `extend` | 時間・統計不足。restart から継続 | check → run | `extend`（`restart_from`） |
| `fix-resources` / `fix-input` | 資源・input・スクリプトを直す | check → input | `fix` |
| `redesign` | 離散化・設計・モデルの欠陥 | check → design | 新 job `initial` または新 exp |
| `rerun` | input を変えず再投入（一過性障害） | check → run | `rerun` |
| `report` | 自動で決めず、原因候補と証拠を人に報告 | phase 据え置き | — |

## simcheck
`simcheck.classify_pbs(run_dir)`（scheduler / resource 層。該当なしは None）、`simcheck.Failure`。software 以降は種別スクリプトが判定する。
