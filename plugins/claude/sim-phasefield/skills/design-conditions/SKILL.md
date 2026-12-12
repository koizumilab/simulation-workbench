---
name: design-conditions
description: Phase Field（フェーズフィールド法）シミュレーションの条件設計（design: vary/fixed・仮説・job 一覧・必要な検証レベル・PBS 見積もり）を行い、design ゲートを通す。比較条件を決めるとき、収束試験やキャリブレーションを設計するとき、job を登録するとき、metadata.yaml の design を書く/直すときに使う。
---

# design-conditions（design）

> 相対パスはこの SKILL.md のあるディレクトリ基準。コマンド実行時は絶対パスに直す。

## 読むもの
- `../../references/core/reporting.md`, `../../references/core/phases.md`, `../../references/core/conventions.md`, `../../references/core/units.md`
- `../../references/core/verification.md`, `../../references/core/physical-validity.md`, `../../references/core/guardrails.md`
- `../../references/type/overview.md`, `../../references/type/plan.md`
- `<workspace>/environment.yaml`（資源の上限）

## 手順
1. `vary`（原則 1 軸）と `fixed` を決める。`design.regime` を決める。
2. **仮説**: `design.hypothesis` に、期待する結果と根拠（vary がどの QoI をどう動かすかの予想）の案を書く（`reporting.md`）。確認は手順 7 で 1 回にまとめる。
3. 数値パラメータの根拠: 既存の convergence exp を `depends_on` に。無ければ先に作る（job 構成は既定で進め、判断ログに残す）。
4. 単位の判断（`units.md`）を判断ログに記録し、`new-job` で job を登録して `design.jobs` に列挙。
5. `verification.required` を `type/plan.md` から選ぶ。閾値を変えるなら `verification.thresholds` と理由。
6. `design.pbs` の見積もり。
7. **図の作成**: 対象系の模式図と条件空間図を `analysis/` に作る（`reporting.md`）。
8. **ユーザー確認（1 回）**: 図を添えて hypothesis・vary/fixed を確認し、あわせて design ゲートの manual ルール（`core.design.figures` など）の ack を取る。aim・system は各 skill で承認済みのため再承認を求めない。`core.design.question_single` は design-aim の承認を ack として扱う。
9. **design ゲート**: `uv run python ../../scripts/simwb.py guard <exp_dir> --gate design`。fail/unknown は `summary`・`ref` に従い修正。error を許容する場合のみ waiver（`guardrails.md`）。
10. 設計確定で `phase: input`、`validate` を通して `prepare-inputs` へ。

## ゲート（design → input）
- [ ] vary 以外は fixed に全て書かれている
- [ ] `design.hypothesis`（期待と根拠）がある
- [ ] 数値パラメータの根拠（`depends_on` または同一 exp 内の収束 job）がある
- [ ] `verification.required` が決まっている
- [ ] 全 job が `design.jobs` と一致（`validate` OK）
- [ ] 単位の判断を判断ログに記録した
- [ ] 模式図・条件空間図を作った（または代替の理由を記録）
- [ ] hypothesis・vary/fixed をユーザーが確認した（図を添えた 1 回）
- [ ] **design ゲート合格**（物性の出典 `core.system.property_traced` を含む）
