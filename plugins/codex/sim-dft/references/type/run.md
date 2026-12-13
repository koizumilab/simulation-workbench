# DFT: run

## 実行コマンド例
```bash
# VASP
mpirun -np $(wc -l < $PBS_NODEFILE) vasp_std > vasp.out 2>&1
# QE
mpirun -np <N> pw.x -nk <npool> -in pw.in > pw.out 2>&1
```
- 並列: VASP は NCORE（≈ √コア数 or ノード当たりコア数の約数）・KPAR（k 点並列、メモリ増）。QE は `-nk`（プール）・`-nd`。
- 資源見積: 小さい試験の 1 SCF 時間 × 予想 SCF 数 × イオンステップ数。

## 監視
- `OSZICAR`: SCF 反復数（NELM に張り付いていないか）、エネルギーの単調性（緩和中）、磁気モーメント。
- `OUTCAR`: `reached required accuracy`、最大力の推移。
- QE: `convergence has been achieved`, `bfgs converged`。

## 推奨セットアップ
- 雛形: `templates/type/submit.sh.run-example`（core の submit.sh の実行コマンド部分）。job ごとの差は params（資源・ENCUT 等）だけ。1 job = 1 計算ディレクトリ。
- 実行後に `uv run python scripts/dft_check.py jobs/<job>/runs/<n>`（verify-results で判定する前の一次確認。run-jobs の完了確認でも使える）。
- バックエンド（CPU/GPU）・並列数・資源の上限は `environment.yaml` から取る。GPU ビルドは CPU ビルドと全エネルギーが小さくずれ得る（`plan.md`「version 依存」）ので、同じ exp 内で混在させない。extend/rerun も同じビルド・同じ version で行う。
- 資源の目安（VASP wiki `Optimizing the parallelization`・`NPAR`、2026-12-12 確認）: NCORE はノード内コア数の約数（ノード間の FFT 通信を避ける。小さなバルクでは NCORE=1・KPAR=k 点数が最適とされる。ベンチマークの出発点の例は NCORE=8・KPAR=4）、KPAR は k 点数の約数（追加メモリが必要。k 点数が素数なら IBZKPT をコピーしゼロ重みの k 点を追加）。NPAR は旧タグで NPAR×NCORE=利用可能 rank 数、NCORE の使用を推奨、両方指定すると NPAR が優先。OpenMP スレッド・GPU ビルドでは NCORE を設定できない（スレッド数で制御。`OMP_PROC_BIND=true|close`・`OMP_PLACES=cores` で NUMA をまたがない）。QE（PWscf user guide 4.4・4.5.2、7.5）: `-nk` は k 点数の約数（k 点数がプール数の倍数なら線形に近いスケール）、線形代数並列（`-nd`）は行列が数百以上のときのみ有効、`-ntg`（task group。`-nt` ではない）は FFT 並列のスケールが悪いときに 4 か 8 を試す、OpenMP は FFT 等を高速化する。ハイブリッド（OMP）はビルド（`--enable-openmp` 等）依存で、使うビルドの対応は `setup.md` で確認すること（version・ビルド別の挙動は未確認）。
- 試験実行で 1 SCF 反復の時間とメモリ（`grep -i 'maximum memory' OUTCAR` は機種・version 依存、QE は `Estimated max dynamical RAM per process`）を測る。

## 失敗の分類（run のとり方）
| 状況 | 対処 |
|---|---|
| walltime 切れ（緩和途中） | extend: 最新 CONTCAR/WAVECAR から継続 |
| メモリ超過（OOM） | KPAR↓、NCORE 調整、ノード当たりプロセス数↓（select の ncpus/mpiprocs） |
| ZBRENT/EDDDAV 等 | fix: check.md の対処で input を直して新 run |
| SCF 不収束 | fix（混合・ALGO）か redesign（磁性初期値） |

## extend / restart
- 緩和未完了（NSW 到達・walltime）: 最新 `CONTCAR` → 新 run の `POSCAR`、可能なら `WAVECAR`/`CHGCAR` を引き継ぐ（ISTART=1, ICHARG=1）。
- QE: `restart_mode='restart'`（同じ outdir。前の run が正常に中断した場合）または最終構造から新規（`startingwfc/startingpot='file'` で波動関数・ポテンシャル再利用）。relax の途中結果は `pw.out` の最終 `ATOMIC_POSITIONS` から取る。
- 再開した run は job.yaml `runs[]` に `reason: extend`, `restart_from` を記録し、前 run の出力は消さない。
- 復旧不能（`ZBRENT` 等）: CONTCAR を POSCAR にコピーし WAVECAR は捨てて ISTART=0 でやり直す（WAVECAR 破損を避ける）。
- 体積緩和（ISIF=3）は Pulay 応力のため、収束後に同じ設定で再緩和を 1 回行う（基底の再設定）。
