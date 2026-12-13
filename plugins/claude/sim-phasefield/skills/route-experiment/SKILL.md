---
name: route-experiment
description: Phase Field（フェーズフィールド法）シミュレーションの入口。experiments/exp_<id>/（1つの比較）の現在の phase を判定し、design-aim・collect-properties・define-system・design-conditions・prepare-inputs・verify-inputs・run-jobs・verify-results・discuss-results・record-experiment のどれを使うかを決める。Phase Field（フェーズフィールド法）の計算を始めるとき、続きを再開するとき、次に何をすべきか分からないときに使う。対応コード: MICRESS, MOOSE, PRISMS-PF, OpenPhase, 自作コード, その他。
---

# route-experiment（Phase Field（フェーズフィールド法）のルーター）

> 相対パスはこの SKILL.md のあるディレクトリ基準。コマンド実行時は絶対パスに直す。

## 手順
1. 対象 exp を特定する。指定が無ければ `uv run python ../../scripts/simwb.py status --no-qstat` で `phase != done` を確認。無ければ `design-aim`。
2. `status` の `guard:` 表示で、phase が越えたゲートが ok でなければ先にそのゲートを通す（担当スキルの「ゲート」節）。
3. `phase` と各 job の `status` から次のスキルを選ぶ。

| 状態 | 次 |
|---|---|
| `<workspace>/environment.yaml` が無い、`.simwb/hooks/VERSION` が無い（hook 未配置）、または `smoke_test.status` が passed でない | `setup-environment` |
| exp なし / phase = aim | `design-aim` |
| phase = system で、`system.properties_required` が false | `define-system` |
| phase = system で、物性 CSV（`properties/<system>.csv`）が無い・必要物性の verified が不足 | `collect-properties` |
| phase = system で、物性が verified で揃っている | `define-system` |
| phase = design | `design-conditions` |
| phase = input、または planned の job あり | `prepare-inputs` |
| prepared の job あり | `verify-inputs` |
| ready / submitted / running の job あり | `run-jobs` |
| 全 job が finished・failed（判定未了） | `verify-results` |
| 全 job が passed / excluded | `discuss-results` |
| phase = done | README の概要を表示。新しい問いは新 exp |
| 記録の作成・修正・検索・不整合 | `record-experiment` |

4. 選んだスキルを読み込んで続ける。phase を飛ばす依頼は、飛ばす phase のゲートが満たされているか確認する。
5. 再開時は先に `simwb.py validate <exp_dir>`。

## 前提知識
- `../../references/core/phases.md`, `../../references/core/conventions.md`, `../../references/type/overview.md`
- 別種別の計算は、その種別の sim-* プラグインを案内する（1 exp = 1 種別）。
