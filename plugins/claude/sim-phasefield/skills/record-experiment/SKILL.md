---
name: record-experiment
description: Phase Field（フェーズフィールド法）シミュレーションの記録を作成・更新・検査する。experiments/exp_<id>/ の metadata.yaml（機械用の正本）・README.md（人間用の記録と判断ログ）・jobs/<job>/job.yaml（パラメータ・投入履歴・検証判定）を規約どおりに保ち、experiments/README.md の一覧を更新する。exp や job の登録、判断・変更の記録、phase の更新、記録の不整合チェック、過去の exp の検索に使う。他のスキルも phase の区切りでこのスキルを使う。
---

# record-experiment（記録）

> 相対パスはこの SKILL.md のあるディレクトリ基準。コマンド実行時は絶対パスに直す。

## 読むもの
- `../../references/core/conventions.md`, `../../references/core/units.md`
- `../../templates/metadata.yaml`, `../../templates/README.md`, `../../templates/job.yaml`

## 操作

| 操作 | 方法 |
|---|---|
| exp 作成 | `simwb.py new-exp <slug>` |
| job 登録 | `simwb.py new-job <exp_dir> <job-id> --param k=v [--seed N]` |
| run 記録 | 投入時に `runs[]` へ追記し `status: submitted`、終了時に `finished, exit_status, resources_used` を記入し `status: finished` |
| 失敗・検証記録 | `failure` / `diagnosis`（`failures.md`）、`verification.<Lv>`、`runs[-1].verdict`、job をまたぐ判定は `verification.exp_level`、`status: passed / failed / excluded` |
| phase 更新 | `phase` と `updated` を更新し判断ログに 1 行追記 |
| 判断の記録 | README 判断ログに追記（`conventions.md`） |
| README 同期 | 正本から概要・系と条件・検証・結果の表を更新 |
| ack / waiver | `guardrails.acks` / `waivers` に追記（`guardrails.md`）。ユーザーが確認した項目のみ。追記後 `guard` を再実行 |
| ゲート評価 | `simwb.py guard <exp_dir> --gate <gate>` |
| 移行 | `validate` に「`migrate` で移行」の WARN が出たとき（旧構造の exp）。① `simwb.py migrate <exp_dir>`（dry-run。差分と手動項目を表示）→ ② 結果をユーザーに提示し承認を得る → ③ `migrate <exp_dir> --apply`（`metadata.yaml.pre-migrate` に退避、README 判断ログに追記）→ ④ 手動項目（`MANUAL` / `CONFLICT`）を 1 つずつ案内し判断を得て編集 → ⑤ `validate`。ユーザーに求めるのは承認と手動項目の判断のみ |
| 検査・一覧 | `simwb.py validate [exp_dir]`（ERROR を解消）、`simwb.py index` |

パスは `uv run python ../../scripts/` 配下。

## 原則
- 正本は metadata.yaml / job.yaml。README だけを直さない。
- 判断ログは追記のみ（訂正は新しい行）。既存 run の記録を消さない。
- phase を進める前に該当ゲートの `guard` を合格させ、進めたら `validate` と `index` を実行する。
- fixed を変える・比較の対象が変わる場合は新 exp を作り `depends_on` で参照する。
