# Phase Field: run

コマンド・module・バックエンド・資源の上限は `environment.yaml` と `setup.md` から取る。MICRESS・MOOSE は CPU 前提で、GPU の有無は結果に影響しない想定（GPU 対応コードを使う場合は同じ exp 内で統一。要確認）。

## 実行コマンド例
```bash
mpirun -np <N> <app>-opt -i input.i > log.out 2>&1        # MOOSE（ログを log.out に残す: pf_check.py の既定検索名）
mpirun -np <N> ./main -i parameters.prm > log.out 2>&1   # PRISMS-PF
```
- 作業ディレクトリは `runs/<n>/`（submit.sh 内で cd）。CSV は `<入力名>_out.csv` として runs/<n>/ に出る。
- 粗大化など長時間計算は walltime 内で checkpoint し、依存ジョブで連鎖（`-W depend=afterok`）。
- 適応格子・適応時間刻みのログ（要素数・Δt 推移）を出力。ログを絞る: `print_linear_residuals = false`。
- 資源: MOOSE は自由度/プロセスが少なすぎると並列効率が落ちる（目安は数千〜1 万自由度/プロセス、要確認）。3D は要素数 × 変数数でメモリを見積もり、小さい試験（短い end_time）で `resources_used` を実測してから本番を投入。
- 入力検査: 投入前に `<app>-opt -i input.i --check-input`（短時間）。

## MICRESS（バッチ実行）
- 実行は driving file を渡すバッチ実行。**コマンド書式・オプションはversion・インストールで要確認**（`<MICRESS 実行ファイル> <.dri>` 形式かどうか等）。`submit.sh` は core のテンプレートから生成（module/環境・ライセンス変数の設定、`cd $PBS_O_WORKDIR/runs/<n>`、標準出力を `log.out` へ）。判定は submit.sh に入れない（結果確認時に `pf_check.py`）。
- **ライセンス**: MICRESS と Thermo-Calc（TQ 利用時）の両方。取得失敗は resource/license（rerun）。ライセンスサーバ・同時実行数の上限を確認し、多 job 投入時は上限内に収める（`select`/依存ジョブで直列化）。
- **ncpus**: 並列化の方式・スレッド数指定は version で要確認。小さい試験で `resources_used`（walltime, mem）を実測してから本番。3D はメモリ（格子点数 × 相数 × 成分数）を見積もる。
- **時間刻み**: 自動制御が基本。履歴（刻みの推移・縮小回数）はログに出る設定にする（出力文言は要確認）。刻みが極小に張り付く run は止めて fix（Δx・界面幅・核生成・温度場の入力を疑う）。
- **restart**: restart ファイルの出力設定・再開方法（.dri のどこで指定するか、ファイル名・拡張子）は要確認。長時間計算は walltime 内で保存し、extend は `runs[].restart_from` を記録。再開前後で相分率・温度・時刻が連続すること、再開時に .dri を変えないことを確認。
- 出力（結果ファイル群・ログ・表形式出力）の名前・拡張子は version で異なる（要確認。チェックリスト 8 節に実名を記録）。表形式出力は `pf_scheil.py --export-csv` で CSV 化して V5 に使う。

## 監視
- 全自由エネルギーの推移（増加は異常）、総組成、相分率、界面位置・速度、Δt の推移（適応時間刻みが極小に張り付く = 硬い挙動・不安定）、NaN。
- 実行中の確認: `tail -n 30 log.out`、`tail runs/<n>/*_out.csv`（`time,total_F,total_c`）。F の増加・組成のドリフトは早期に止めて fix へ（walltime の浪費を避ける）。
- 完走後に `uv run python scripts/pf_check.py runs/<n> --t-end <end_time>`（check）。

## extend / restart
- MOOSE: `[Outputs] checkpoint = true`（間隔は `time_step_interval` など。wall-time 基準の間隔指定は version による → 要確認）→ `--recover`。別の run ディレクトリで再開する場合は前 run の `*_cp` を新 run へコピー（引数の仕様は version による → 要確認）。job.yaml の `runs[].restart_from` に元 run を記録。
- 自作コード: 場のスナップショット + 時刻 + 乱数状態を保存して再開。再開前後で F・総組成が連続すること（再開点で跳びがない）を確認。
- extend で input を変えない（変える場合は新 job/新 exp）。再開後の時系列は run をまたいで連結して解析（時刻の重複行に注意）。
- 乱数を使う場合は再開後も seed の扱い（同じ列を継続するか）を記録。

## 長時間・多 job の運用
- W→0 や Δx 細分化の水準は計算量が大きく違う（上記コスト見積もり）。walltime は水準ごとに設定し、粗い水準で実測した時間から外挿。
- 粗大化は終了時刻に依存する。design で決めた end_time をスケーリング域まで取れているか、早期に F(t)・R(t) で確認し、不足なら extend。
