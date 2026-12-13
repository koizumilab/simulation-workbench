# MD の環境整備

前提（研究室）: コードは **LAMMPS / GROMACS**（`overview.md` 参照）。GPU は NVIDIA のみ（型番混在）。**ビルド済みの有無は要確認**（無ければ下のビルド骨子）。

## 調査（読み取りのみ）
`simenv.py` が PBS・module・GPU・MPI・ネットワークを自動調査し、`md_env.py` が次を出す: `lmp*` の `-h` から**version・Installed packages・GPU/KOKKOS/MANYBODY/KSPACE の有無**、`gmx`/`gmx_mpi` の `--version` から**version・精度・MPI・GPU support**。手で調べる補足:
1. GPU 型番・compute capability: `nvidia-smi --query-gpu=name,compute_cap,memory.total --format=csv`（GPU ノード上、型番ごと）。
2. 使う力場・ポテンシャルの形式に必要なパッケージ（LAMMPS）が入っているか（`has` と力場の style を照合）。MLIP-MD は追加パッケージ・外部ライブラリが要る（要確認）。
3. GROMACS の GPU: `gpu_support` が `CUDA` か `disabled`。MPI ビルド（`gmx_mpi`）かスレッド MPI かで起動が違う。

## ビルド手順（OSS・骨子。未ビルドの場合のみ。要確認: version・オプション名）
LAMMPS（公式 CMake 手順）:
```
cmake -S cmake -B build -D BUILD_MPI=on -D PKG_MANYBODY=on -D PKG_KSPACE=on [-D PKG_GPU=on -D GPU_API=cuda -D GPU_ARCH=sm_<NN>] [-D PKG_KOKKOS=on -D Kokkos_ENABLE_CUDA=on -D Kokkos_ARCH_<ARCH>=on]
cmake --build build -j && cmake --install build --prefix $PREFIX
```
GROMACS（公式 install guide）:
```
cmake -S . -B build -D GMX_MPI=on [-D GMX_GPU=CUDA] -D GMX_BUILD_OWN_FFTW=ON -D CMAKE_INSTALL_PREFIX=$PREFIX
cmake --build build -j && cmake --install build
```
- 型番ごとに別ビルド。ビルドは承認後、対話・ビルド用 queue で。version・`-h`/`--version` の出力を `environment.yaml` の `code.build` に記録。

## バックエンド別の違い
| | CPU | GPU |
|---|---|---|
| LAMMPS | MPI | GPU または KOKKOS パッケージ（`-sf gpu` / `-k on g N -sf kk`。要確認） |
| GROMACS | `gmx_mpi mdrun` | `gpu_support: CUDA` のビルドで `-nb gpu` 等（要確認） |
| 資源 | `ncpus`・`mpiprocs`・`ompthreads` | `ngpus` 追加 |
| 再現 | 並列数・ビルドで軌跡が変わる | さらにバックエンド・精度（mixed/double）でも変わる。統計量で比較（V7） |
GPU 無し環境は CPU ビルドのみで進める（`resources` に `ngpus` を入れない）。

## 動作確認（smoke test）
- LAMMPS: `templates/type/lammps/in.min.lmp` → `in.run.lmp` の最小系（数百原子・短時間）。GROMACS: `templates/type/gromacs/em.mdp` → `md.mdp`。いずれも `submit.sh` から 1 job 投入。
- 成功判定: 正常終了、熱力学量に NaN が無い、エネルギー・温度が妥当。`resources_used` を記録。GPU ビルドは CPU と統計的に一致するか確認。

## plan への引き継ぎ
- `system` に コード・version・精度・バックエンド・実行ファイルを記録。exp は 1 つのビルドに固定。
- 系サイズの上限は smoke test の ns/day・メモリ実測から。
