# DEM: run

## 実行コマンド例
```bash
mpirun -np <N> lmp -in in.dem.lammps -var STAGE 1 -var SEED 5330 -var DT 1e-5 -log log.lammps -screen none     # LAMMPS
mpirun -np <N> lmp_liggghts -in in.dem.liggghts -var STAGE 1 -var SEED 5330 > log.liggghts 2>&1                  # LIGGGHTS
yade -j $OMP_NUM_THREADS -n -x script.py
```
- 実行ファイル名（`lmp`/`lmp_mpi`/`lmp_liggghts` 等）・バックエンド（CPU/GPU/KOKKOS）・資源上限は `environment.yaml` から取り、exp 内で固定する（GPU の有無・型番・並列数で軌道が分岐するため、QoI は統計量で比較）。job の差分は `-var` のみ（`submit.sh` は core のテンプレートから生成）。
- 段: 粒子生成 → 重力堆積/圧縮 → 安定化（運動エネルギー減衰を確認）→ 載荷/流動。充填段は再利用する場合 restart ファイルを保存し、job.yaml の run 要素（`restart_from`）または判断ログに充填の出典 run を記録。
- 並列: 空間分割の負荷不均衡（粒子が偏在する系は `balance`/`fix balance`）。粒子数が少ない（~数千以下）なら並列数を増やしても速くならない。YADE は OpenMP（`-j`）で並列、MPI なし（`yade-mpi` は別構成）。

## 監視
- 粒子数（流出・消失）、運動エネルギー、最大重なり、壁力、`Lost atoms`、ステップ速度、LIGGGHTS は `f_ts[1]`/`f_ts[2]`（Δt 余裕度）、LAMMPS はログの `Dangerous builds`。
- 途中経過の確認: `uv run python scripts/dem_check.py runs/<n>`（結果確認時に実行する。ジョブには入れない。実行中は終了マーカー無しで V0 fail 表示になるので thermo の推移を見る）。

## 資源見積り
- 計算量 ∝ 粒子数 × ステップ数。ステップ数 = 物理時間 / Δt。載荷時間 = ひずみ / ひずみ速度（準静的ほど長い）→ walltime 切れ前に restart を定期保存（`restart N file`）。

## extend / restart
- `write_restart`/`read_restart`（LIGGGHTS/LAMMPS とも read_restart 後に材料・接触・壁・fix を再定義する。雛形 `in.dem.*` の STAGE=2 参照。LAMMPS で接触履歴が restart に残るかは version 依存・要確認）。載荷の継続は同じ載荷速度・同じ Δt で。
- walltime 切れ・未平衡は check → run (extend) で `runs/<n+1>` に継続。
