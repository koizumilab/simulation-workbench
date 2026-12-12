---
name: run-jobs
description: Phase Field（フェーズフィールド法）シミュレーションの job を OpenPBS（qsub）で投入し、状態を監視し、job.yaml の runs[] に記録する（run）。投入、依存ジョブ・配列ジョブ、再投入（fix/extend/restart）、qstat での確認、walltime 切れへの対応に使う。
---

# run-jobs（run）

> 相対パスはこの SKILL.md のあるディレクトリ基準。コマンド実行時は絶対パスに直す。

## 読むもの
- `../../references/core/reporting.md`, `../../references/core/pbs.md`, `../../references/core/conventions.md`, `../../references/core/units.md`
- `../../references/type/run.md`

## 手順
1. 投入前: `runs/<n>/` を作り `submit.sh` の run 番号を合わせる。ジョブに判定を入れない（`verification.md`）。
2. **input ゲート**: hook は `.guard/input.json` が合格・非 stale でないと qsub を拒否する。拒否されたら `verify-inputs` に戻る。
3. 投入する job・資源見積もり・input ゲート結果を 1 回にまとめて提示し、承認を得てから job ディレクトリで `qsub submit.sh`（多段・配列・run の扱いは `units.md`）。hook が規約違反を止めたら理由に従い修正。
4. 直後に `runs[]` へ追記し `status: submitted`（`conventions.md`）。
5. 監視: `simwb.py status <exp_dir>`。観点は `type/run.md`。異常は個別 `qdel` → check。
6. 終了後: `Exit_status` と `resources_used` を記入し `status: finished`。全 job 終了で `phase: check`、判断ログを追記し `verify-results` へ。

## 報告
投入・監視の報告には進行状況の図（時系列、資源使用、job 状態）を添える（`reporting.md`）。

## 再投入
reason は `failure.action`（`failures.md`）に従う: `fix`（input・資源の誤り。前 run の `failure` と `diagnosis` を記入済みであること）、`rerun`（一過性障害）、`extend`（`type/run.md` の restart で継続、`restart_from` を記入）。いずれも新 run で、物理条件は変えない。

## 禁止
一括 qdel、他人のジョブの操作、run ディレクトリの上書き、`runs[]` の既存要素の削除。
