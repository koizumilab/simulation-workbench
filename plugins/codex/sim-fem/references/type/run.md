# FEM: run

## 実行コマンド例
```bash
abaqus job=model input=model.inp cpus=$NCPUS mp_mode=mpi interactive
mpirun -np <N> moose-opt -i input.i
mpirun -np <N> python3 solve.py      # FEniCS
```
- 実行ファイル・MOOSE のアプリ名・version・並列数・資源上限は `environment.yaml` から取り、exp 内で固定する。
- ライセンス: トークン数を PBS 資源（`-l` のライセンスリソース）で確保できる場合は指定。
- 直接法ソルバはメモリ律速 → `mem` を指定。大規模は反復法（AMG 前処理）。

- CalculiX: `ccx -i <job名>`（拡張子なし）。`OMP_NUM_THREADS`/`CCX_NPROC_EQUATIONS` で並列（要確認: version・ビルド依存）。
- Gmsh メッシュ生成はヘッドノード/ジョブ前処理で実行し、生成メッシュを run ではなく job 直下に置いて全 run で共有。
- 実行ごとに `runs/<n>/` へ作業ディレクトリを移し、Abaqus は `job=` を run 内で固定名にする（`.sta/.msg/.dat/.odb` が run に閉じる）。

## 監視
- Abaqus `.sta`（増分・反復・時間）、`.msg`（残差・カットバック）、`.dat`（警告）。MOOSE: 非線形/線形残差の出力。
- カットバックの頻発・増分が最小値に張り付く → 早期に止めて check。

## 終了直後の check
- `uv run python scripts/fem_check.py jobs/<job>/runs/<n> --exit-status <qstat の Exit_status>` で V0/V1 を一次判定。`--inc-csv` でΔt 履歴を残す。
- 失敗の典型: walltime 超過（restart で extend）/ ライセンス取得待ち・不足（`.log` に出る。再投入）/ 直接法のメモリ不足（`mem` 増）/ 収束失敗（fix: input 修正）。

## extend / restart
- Abaqus `*RESTART, WRITE` → `abaqus job=new oldjob=model`。MOOSE: `checkpoint` + `--recover`。
- 陽解法のリスタートは出力間隔・エネルギー履歴の連続性を確認（再開点でのエネルギー段差）。
