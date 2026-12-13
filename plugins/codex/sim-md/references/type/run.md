# MD: run

## 実行コマンド例
```bash
mpirun -np <N> lmp -in in.lmp -log log.lammps
gmx grompp -f md.mdp -c npt.gro -t npt.cpt -p topol.top -o md.tpr
mpirun -np <N> gmx_mpi mdrun -deffnm md -ntomp $OMP_NUM_THREADS
```
- 段（em → nvt → npt → md）を 1 job 内で順に実行するか、依存ジョブで連鎖。
- 雛形: `templates/type/lammps/in.{min,run}.lmp` + `ff.lmp`（`in.run.lmp` が NVT/NPT/本計算/NVE を共通化）、`templates/type/gromacs/{em,md}.mdp`（`md.mdp` の段別の差は冒頭の表）。job は params の差分のみ（`input.md`「配置」）。

```bash
# LAMMPS（段ごとにログを分ける: md_check.py が全ログを検査）
mpirun -np <N> lmp -in in.min.lmp -log log.min.lammps
mpirun -np <N> lmp -in in.run.lmp -v rst_in min.rst -v tag nvt -v ensemble nvt -v velinit yes -v seed <seed> -v nsteps 100000 -log log.nvt.lammps
mpirun -np <N> lmp -in in.run.lmp -v rst_in nvt.rst -v tag npt -v ensemble npt -v nsteps 500000 -log log.npt.lammps
mpirun -np <N> lmp -in in.run.lmp -v rst_in npt.rst -v tag prod -v ensemble npt -v nsteps 5000000 -v dump yes -log log.prod.lammps
# GROMACS
gmx grompp -f em.mdp -c start.gro -p topol.top -o em.tpr && gmx mdrun -deffnm em
gmx grompp -f nvt.mdp -c em.gro -r em.gro -p topol.top -o nvt.tpr && gmx mdrun -deffnm nvt   # -r は位置拘束(-DPOSRES)時のみ。nvt.mdp/npt.mdp は md.mdp 冒頭の段表から生成
gmx grompp -f npt.mdp -c nvt.gro -t nvt.cpt -p topol.top -o npt.tpr && gmx mdrun -deffnm npt
```
- 時間制限: GROMACS `mdrun -maxh <walltime の 0.95 倍程度>`（終了時に checkpoint を書く）、LAMMPS `timer timeout HH:MM:SS every 1000`（雛形に設定済み。時間は `submit.sh` の walltime に合わせる。打切り後に `write_restart` が走る）。打切りでも正常終了マーカーが出るので、最終ステップが目標に達したかを check で確認。
- バックエンド（CPU/GPU/KOKKOS）・精度・資源の上限は `environment.yaml` から取り、GPU/MPI/OpenMP 構成は run ごとに記録（性能と V7）。バックエンド・並列数で軌跡が分岐するので、同じ exp 内で混在させず、extend/rerun も同じ version・バックエンドで行う。GROMACS は `-ntomp` と MPI ランク数の積 = ncpus。

## 監視
- thermo: 温度・圧力・ポテンシャルエネルギー・密度/体積の推移、NaN、`Lost atoms`、`Out of range atoms`、ステップ速度（ns/day）。
- GROMACS: `LINCS WARNING`, `Fatal error`, `.log` の性能。

## extend / restart
- LAMMPS: `write_restart` / `read_restart` で継続、`reset_timestep` しない（時間軸を連続に）。雛形（`in.run.lmp`）は `-v rst_in prod.rst -v tag prod2` で継続。`pair_style`/`kspace`/`fix` は restart に完全には保存されないので `ff.lmp` と fix を再指定（雛形に含む）。
- GROMACS: `gmx convert-tpr -extend <ps>` + `mdrun -cpi md.cpt -append`。
- `restart` コマンドの交互ファイル（`*.a.rst`/`*.b.rst`）は書込み中の破損に備える。extend には更新時刻が新しく完全なほうを使う。
- 継続は job.yaml の新しい run 要素に `reason: extend, restart_from: <n>`。解析時は run を連結して 1 本の時系列にする。
- 解析前の連結: `md_extract.py` で run ごとに CSV 化 → `simwb.py concat all.csv r1.csv r2.csv`（restart 境界の重複と、古い checkpoint から再開した場合の巻戻り区間は後の run を優先）。
- GROMACS で `-append` を使わない場合は part ファイル（`md.part0002.xtc`）が増える。`gmx trjcat`/`gmx eneconv` で連結。
