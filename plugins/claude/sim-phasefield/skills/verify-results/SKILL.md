---
name: verify-results
description: Phase Field（フェーズフィールド法）シミュレーションの実行結果を検証する（check）。正常終了・反復収束・離散化収束・統計収束・系サイズ・保存則・ベンチマーク・再現性（V0–V7）を判定し、失敗時は原因を診断して fix/extend/redesign を決める。結果の確認、テスト、デバッグ、収束確認、エラー調査に使う。
---

# verify-results（check）

> 相対パスはこの SKILL.md のあるディレクトリ基準。コマンド実行時は絶対パスに直す。

## 読むもの
- `../../references/core/verification.md`, `../../references/core/failures.md`, `../../references/core/reporting.md`
- `../../references/core/physical-validity.md`, `../../references/core/guardrails.md`
- `../../references/type/check.md`

## 手順
1. 対象は全 job の最新 run。job 数が多ければ `sim-phasefield-checker` エージェントで job ごとに並列に V0/V1 を判定させ、結果を job.yaml に記録する。
2. 種別の `*_check.py` を全 job の最新 run に実行し（規約は `verification.md`）、出力を出発点に V0 → V1 を確定。`unknown` はまず agent がログ・出力で確認し、確定できないものだけユーザーに聞く。閾値は `verification.md`「閾値」。
3. **fail の分類**: `failures.md` の層を上流から切り分け、`runs[-1].failure` に記録（V0 fail は必ず category を持つ）。
4. `verification.required` の残りを判定（`simwb.py conv|gci|blockavg|concat`、成果は `analysis/verification/`）。
5. 記録: job 単位は `job.yaml: verification` と `runs[-1].verdict`、job をまたぐ判定は `verification.exp_level`。`status` を passed / failed / excluded に。README の検証表を更新。
6. **物理的妥当性**（`physical-validity.md`）を確認し V5/V6 の evidence に残す。違反は `failure` に分類。
7. **check ゲート**: 先に種別の抽出スクリプトでガードレールが読む CSV を作り（`type/check.md`）、`uv run python ../../scripts/simwb.py guard <exp_dir> --gate check`。manual は根拠を整理して該当項目をまとめて 1 回確認し ack、waiver は理由と判断ログ。
8. 遷移は `failure.action` に従い判断ログに理由を追記（`phases.md`, `failures.md`）。全 job が pass/n/a なら `phase: analyze` → `discuss-results`。

## 診断（`runs[-1].diagnosis`）
症状 → 原因の仮説 → 確認方法と結果 → 対処。推測のまま対処しない。分類は `failure`、経緯は `diagnosis`。fail・pass の報告には、判定の根拠を示す時系列と閾値を重ねた png（`analysis/`）を埋め込み、結果・原因・考察のセットで述べる（`reporting.md`）。

## ゲート（check → analyze）
- [ ] 全 job で required の全レベルに verdict と evidence がある
- [ ] required の verdict は `pass` か `n/a` のみ
- [ ] fail の run は全て `failure.category` がある
- [ ] excluded の job は理由が判断ログにある
- [ ] **check ゲート合格**
