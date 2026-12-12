# OpenPBS 運用

## submit.sh（ファイル名は `submit.sh` 固定）
- 雛形は `templates/submit.sh`。`-N`・queue・`select`・`walltime`・`-j oe`・`-o runs/<n>/pbs.log` を指定し、`cd "$PBS_O_WORKDIR/runs/<n>"` で run ディレクトリを作業場所にする。
- `ncpus = mpiprocs × ompthreads`。`OMP_NUM_THREADS` を明示。module はバージョン固定。
- walltime は見積もり × 1.3。長時間は restart 前提で分割し `-W depend=afterok:` で連鎖。
- 判定（V0–V7）・種別スクリプトをジョブに入れない（`verification.md`「判定の実行タイミング」）。
- hook `pbs_guard.py`（プラグインに同梱せず、setup が `.simwb/hooks/` とプロジェクトの設定に配置。未配置なら `setup-environment`）が qsub 前に規約（`-N`・`select`・`walltime`・パス・`metadata.yaml`/`job.yaml` の存在・input ゲート合格）を検査する。

## 操作
投入 `qsub`（依存 `-W depend=afterok:`、配列 `-J`）、状態 `qstat -u`/`qstat -xf`、停止 `qdel <id>`（個別のみ。一括削除は配置済みの hook が止める）、保持/解放 `qhold`/`qrls`、ノード `pbsnodes`。

## Exit_status

| 値 | 意味 | 次 |
|---|---|---|
| 0 | 正常終了（アプリ成功とは限らない） | V0 で出力確認 |
| 1–255 | スクリプト/アプリの終了コード | ログ確認 → fix |
| 256+n | シグナル n で終了 | `failures.md` で resource / scheduler を判別 |
| 負値 | PBS 側の起動失敗 | 資源・ノード・環境を確認 |

層分けは `failures.md`。`simcheck.py classify <run_dir>` が Exit_status と `pbs.log` から判定する。

## 記録
投入直後に `job.yaml: runs[]` へ `run, reason, pbs_id, submitted`、終了後に `exit_status` と `resources_used` を記録（次回見積もり用）。
