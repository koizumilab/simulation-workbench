---
name: plan-experiment
description: Phase Field（フェーズフィールド法）シミュレーションの exp を計画する（P1 目的・QoI・判定基準 → P2 材料系/対象系 → P3 条件設計と job 一覧・必要な検証レベル）。新しい比較を始めるとき、収束試験やキャリブレーションを設計するとき、metadata.yaml を書く/直すときに使う。
---

# plan-experiment（P1–P3）

> 相対パスはこの SKILL.md のあるディレクトリ基準。コマンド実行時は絶対パスに直す。

## 読むもの
- `../../references/core/reporting.md`, `../../references/core/phases.md`, `../../references/core/conventions.md`, `../../references/core/units.md`
- `../../references/core/verification.md`, `../../references/core/physical-validity.md`, `../../references/core/guardrails.md`
- `../../references/type/overview.md`, `../../references/type/plan.md`

## 手順
1. **exp 作成**: `record-experiment` で `new-exp <slug>`。類似 exp が無いか `experiments/README.md` を確認。ワークスペースに `AGENTS.md` が無ければ `../../templates/AGENTS.md` から作る。
2. **P1 aim**（ユーザーに確認する論点。未定の項目だけを 1 回にまとめて聞く。`conventions.md`「ユーザーへの確認」）: `question` は 1 文（比較が 2 つ以上なら exp を分ける）。`hypothesis` は期待する結果と根拠を必ず書く（`reporting.md`）。`qoi` は名前・単位・`tolerance`（検出したい差より十分小さく）・`plausible_range`/`plausible_source`。`decision` と `kind` を決める。
3. **P2 system**: `system` を種別 schema（`../../references/type/schema.json`）に沿って埋める。パラメータは出典付き。
4. **P3 design**:
   - `vary`（原則 1 軸）と `fixed`。`design.regime` を決める。
   - 数値パラメータの根拠: 既存の convergence exp を `depends_on` に。無ければ先に作る（job 構成は既定で進め、判断ログに残す）。
   - 単位の判断（`units.md`）を判断ログに記録し、`new-job` で job を登録して `design.jobs` に列挙。
   - `verification.required` を `type/plan.md` から選ぶ。閾値を変えるなら `verification.thresholds` と理由。
   - `design.pbs` の見積もり。
5. **design ゲート**: `uv run python ../../scripts/simwb.py guard <exp_dir> --gate design`。fail/unknown は `summary`・`ref` に従い修正。manual は根拠を整理して該当項目をまとめて 1 回確認し ack、error を許容する場合のみ waiver（`guardrails.md`）。
6. 報告: 対象系の模式図と条件空間図を `analysis/` に作り、aim・system・design の承認を求めるときに埋め込む（`reporting.md`）。
7. 設計確定で `phase: input`、`validate` を通して `prepare-inputs` へ。

## ゲート（P3 → P4）
- [ ] question 1 文、hypothesis（期待と根拠）、QoI に tolerance がある
- [ ] vary 以外は fixed に全て書かれている
- [ ] 数値パラメータの根拠（`depends_on` または同一 exp 内の収束 job）がある
- [ ] `verification.required` が決まっている
- [ ] system / params が schema に適合、全 job が `design.jobs` と一致（`validate` OK）
- [ ] 単位の判断を判断ログに記録した
- [ ] 模式図・条件空間図を作った（または代替の理由を記録）
- [ ] **design ゲート合格**
