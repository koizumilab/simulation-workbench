---
name: design-aim
description: Phase Field（フェーズフィールド法）シミュレーションの exp を作成し、目的（aim: 問い・QoI・許容差・判定基準）を確定する。新しい比較を始めるとき、exp を作るとき、aim を書く/直すときに使う。
---

# design-aim（aim）

> 相対パスはこの SKILL.md のあるディレクトリ基準。コマンド実行時は絶対パスに直す。

## 読むもの
- `../../references/core/reporting.md`, `../../references/core/phases.md`, `../../references/core/conventions.md`
- `../../references/type/overview.md`, `../../references/type/plan.md`
- `<workspace>/environment.yaml`（無ければ `setup-environment` へ）

## 手順
1. **exp 作成**: `record-experiment` で `new-exp <slug>`。類似 exp が無いか `experiments/README.md` を確認。ワークスペースに `AGENTS.md` が無ければ `../../templates/AGENTS.md` から作る。
2. **aim の確認**（ユーザーに確認する論点。未定の項目だけを 1 回にまとめて聞く。`conventions.md`「ユーザーへの確認」）:
   - `question` は 1 文（比較が 2 つ以上なら exp を分ける）。
   - `qoi` は名前（`../../references/type/schema.json` の `qoi_names` に揃える）・単位・`tolerance`（検出したい差より十分小さく）・`plausible_range`/`plausible_source`。
   - `decision`（結論の判定基準）と `kind`。
   - **物性値が必要か**（`properties_required`）。DFT の収束試験など物性を使わない exp は false と理由。既定は true。
   - 仮説（`design.hypothesis`）は vary を決めた後に `design-conditions` で書く。ここでは聞かない。
3. 反映: `metadata.yaml` の `aim` と `system.properties_required`（false なら `properties_waiver_reason`）を埋め、判断ログに追記。承認された question は `guardrails.acks` に `core.design.question_single` として記録する（design ゲートで再確認しない。`guardrails.md`）。`simwb.py validate`。
4. **完了**: `phase: system` に更新し、物性値が必要なら `collect-properties`、不要なら `define-system` へ。

## ゲート（aim → system）
- [ ] question が 1 文
- [ ] QoI に name・unit・tolerance があり、plausible_range と出典がある（無ければ理由）
- [ ] decision（判定基準）が書かれている
- [ ] 物性値の要否（`properties_required`）を確認し、false なら理由がある
- [ ] `validate` が通る
