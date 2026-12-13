---
name: verify-inputs
description: Phase Field（フェーズフィールド法）シミュレーションの input と submit.sh を投入前に点検する（input（点検）、dry-check）。設計（metadata.yaml / job.yaml）との一致、job 間の差分が vary と seed だけであること、種別ごとの点検表、PBS 資源指定、小規模試験での起動を確認し、合格した job を投入可能（ready）にする。input の確認・レビュー、投入前チェックに使う。
---

# verify-inputs（input）

> 相対パスはこの SKILL.md のあるディレクトリ基準。コマンド実行時は絶対パスに直す。

## 読むもの
- `../../references/type/input.md`, `../../references/core/pbs.md`
- `../../references/core/conventions.md`, `../../references/core/guardrails.md`

## 手順
1. **設計との一致**: input が `design.fixed` と `params` を反映しているか。
2. **job 間差分**: 差が vary と seed だけか。`sources` / `inputs_from` の sha256 が実体と一致するか。
3. **schema**: `simwb.py validate <exp_dir>` が system / params の違反を出さない（PyYAML が無ければ手で照合）。
4. **点検表**: `type/input.md` を全項目確認。種別の自動チェックがあれば実行。
5. **submit.sh**: `pbs.md` の項目。`{{` の置換漏れなし。ジョブに判定が入っていない。
6. **小規模試験**: 小規模で起動して確認（不要なら理由を判断ログに）。出力は `runs/` に置かない。
7. **input ゲート**: `uv run python ../../scripts/simwb.py guard <exp_dir> --gate input`。manual は根拠を整理して該当項目をまとめて 1 回確認し ack、許容する error は waiver。合格するまで ready にしない（hook が qsub の前提にする）。
8. **記録**: 合格 job を `status: ready`、不合格は `prepared` のまま問題点を判断ログへ（→ `prepare-inputs`）。全 job が ready なら `phase: run` で `run-jobs` へ。

## ゲート（input → run）
- [ ] 全 job に input 一式と submit.sh がある
- [ ] job 間差分が vary と seed だけ
- [ ] 点検表が全て OK
- [ ] 小規模試験済み、または不要な理由を記録
- [ ] **input ゲート合格**（評価後に metadata/job/input を変えていない）
