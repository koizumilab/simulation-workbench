# DEM の環境整備

前提（研究室）: 主コードは **LAMMPS（GRANULAR パッケージ）**。GPU は NVIDIA のみ（型番混在）。LIGGGHTS・YADE は既存記述（`input.md`）に従い、所在確認のみ。**ビルド済み LAMMPS の有無は要確認**（無ければ下のビルド骨子）。

## 調査（読み取りのみ）
`simenv.py` が PBS・module・GPU・MPI・ネットワークを自動調査し、`dem_env.py` が `lmp*` の `-h` から**version・Installed packages・GRANULAR/GPU/KOKKOS/MPI の有無**を出す（実行ファイルごと。`--prefix` で install 先の `bin/` も探す）。手で調べる補足:
1. GRANULAR が `false` なら granular の pair/fix が使えない → 別ビルドを探すか下のビルド。
2. GPU 型番・compute capability: `nvidia-smi --query-gpu=name,compute_cap,memory.total --format=csv`（GPU ノード上。型番ごとに記録）。
3. KOKKOS/GPU を使う場合のみ: ビルド時の arch。**GRANULAR の全 style が GPU/KOKKOS 対応とは限らない**（要確認: 使う pair/fix の対応状況は LAMMPS 公式 doc の style 表）。
4. LIGGGHTS（`lmp_liggghts`）・YADE の所在（`which`。`--version` は有効性・副作用が未確認のため実行しない。version は手で確認）。

## ビルド手順（OSS・骨子。未ビルドの場合のみ。要確認: version・オプション名）
公式（LAMMPS manual, Build の CMake 手順）:
```
git clone -b stable https://github.com/lammps/lammps.git && cd lammps
cmake -S cmake -B build -D BUILD_MPI=on -D PKG_GRANULAR=on [-D PKG_GPU=on -D GPU_API=cuda -D GPU_ARCH=sm_<NN>] [-D PKG_KOKKOS=on -D Kokkos_ENABLE_CUDA=on -D Kokkos_ARCH_<ARCH>=on]
cmake --build build -j && cmake --install build --prefix $PREFIX
```
- GPU/KOKKOS は別バイナリに分けると管理しやすい（型番ごとに別ビルド）。arch の指定方法は要確認。
- ビルドは承認後、対話・ビルド用 queue で。version（タグ/hash）と `lmp -h` の出力を `environment.yaml` の `code.build` に記録。

## バックエンド別の違い
| | CPU（MPI） | GPU（GPU/KOKKOS） |
|---|---|---|
| 資源 | `ncpus`・`mpiprocs` | `ngpus` 追加（要確認: 1 rank = 1 GPU か） |
| 起動 | `mpiexec lmp -in` | `-sf gpu -pk gpu <N>` / `-k on g <N> -sf kk`（要確認） |
| 再現 | 並列数で粒子の順序・丸めが変わる | さらにバックエンド・型番でも変わる。差は統計一致（V7）で見る |
| 注意 | | 小規模系は CPU が速い場合あり。GPU 無し環境では CPU のみで進める |

## 動作確認（smoke test）
- `templates/type/in.dem.lammps` を小粒子数（数千）・短時間にした最小 input で `submit.sh` から 1 job 投入。正常終了、熱力学出力に NaN/lost atoms が無いことを確認し、`resources_used` を記録。
- GPU ビルドがあれば同じ input を CPU/GPU で実行し、準静的 QoI が統計的に一致することを確認。

## plan への引き継ぎ
- `system` に コード・version・バックエンド（cpu/gpu/kokkos）・使う実行ファイルを記録。exp は 1 つの実行ファイルに固定。
- 粒子数の上限は smoke test の実測（メモリ・時間）から。GPU 無しなら `params` の資源に `ngpus` を入れない。
