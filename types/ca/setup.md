# CA（ExaCA）の環境整備

前提（研究室）: GPU は **NVIDIA のみ（型番は混在）**。ExaCA・Kokkos は**未ビルドから開始**する（install → build → smoke test）。CPU のみの環境も対象。出典: ExaCA 2.1.0 README（LLNL/ExaCA）で確認した事項は下に出典付きで記す。**ExaCA・Kokkos の version は `simsetup.py run --exaca-version <tag> --kokkos-version <tag>` で明示指定する**（未指定は推測せず停止、exit 2）。version で変わる箇所と README に無い事項は「要確認」。

## 依存（ExaCA 2.1.0 README）
| 依存 | version | 備考 |
|---|---|---|
| CMake | 3.11 以上 | |
| Kokkos | 4.0 以上 | README の例は `--branch 4.0.00`。バックエンド（OpenMP / CUDA）は **Kokkos のビルドで決まる** |
| MPI | 必須 | GPU ビルドは **GPU-aware MPI**（要確認: クラスタの MPI が対応か） |
| nlohmann/json | 3.10 以上 | 既定で ExaCA が自動取得。計算機がネットに出られない場合は外部ビルドして `CMAKE_PREFIX_PATH` に追加 |
| CUDA | GPU ビルドのみ | toolkit の version は GPU の compute capability に対応するもの |
| GoogleTest | 任意 | `ExaCA_ENABLE_TESTING=ON` のとき |

## 調査（ビルド前、読み取りのみ）
`simenv.py` が 1〜4 を自動調査し、CA 固有の `ca_env.py` が GPU の compute capability から `Kokkos_ARCH_*` 候補を出す（`--build-dir` で既存ビルドの `CMakeCache.txt` から有効バックエンド・arch を読む）。出力の `unknown` と、下の補足だけ手で調べる。
1. `nvidia-smi --query-gpu=name,compute_cap,memory.total --format=csv`（GPU ノード上で。型番・compute capability・デバイスメモリ）。**型番が複数あるときは型番ごとに記録**。
2. `module avail`: cmake / gcc（C++17）/ cuda / openmpi（CUDA-aware か）の候補。`mpirun --version`、`ompi_info --parsable --all | grep mpi_built_with_cuda_support`（Open MPI の場合、要確認）。
3. `qstat -Q` / `pbsnodes -a`: GPU 資源名（`ngpus` 等）、GPU ノード用 queue、**型番を指定する資源・ノードプロパティの有無**（要確認）。
4. 計算ノードの外部ネットワーク可否（`git clone`・JSON の自動取得に影響）、ビルドを走らせてよい場所（ログインノードの制限、ビルド用 queue）。

## compute capability → Kokkos アーキテクチャ（`-D Kokkos_ARCH_*=ON`）
| compute_cap | フラグ | 代表例 |
|---|---|---|
| 6.0 / 6.1 | `PASCAL60` / `PASCAL61` | P100 / GTX 10xx |
| 7.0 / 7.5 | `VOLTA70` / `TURING75` | V100 / RTX 20xx |
| 8.0 / 8.6 / 8.9 | `AMPERE80` / `AMPERE86` / `ADA89` | A100 / RTX 30xx・A40 / RTX 40xx・L40 |
| 9.0 | `HOPPER90` | H100 |
| 10.0 / 12.0 | `BLACKWELL100` / `BLACKWELL120` | B200 / RTX 50xx（compute capability は要確認） |
対応表は Kokkos の version で増える。Kokkos CHANGELOG（develop）から読んだ追加 version: AMPERE87（8.7、Jetson）= 4.7.00（識別子が明記）。HOPPER90 = 4.0.00、ADA89 = 4.0.01、BLACKWELL100 = 4.6.01 は「対応追加」の記述からの推定（要確認。公式ドキュメントの arch 一覧は取得できず）。BLACKWELL120 は cmake にあるが追加 version を確認できず要確認。ExaCA README の例は Kokkos 4.0.00 なので ADA89 には使えない（4.0.01 以上を指定）。使う Kokkos の `Kokkos_ARCH_*` 一覧で再確認。**フラグが実機と合わないと動かない／遅い**。

## ビルド手順（ExaCA 2.1.0 README の手順）
型番ごとに別の install ディレクトリを作る（`$PREFIX/kokkos-<arch>`, `$PREFIX/exaca-<arch>`）。CPU ビルドは `kokkos-omp`, `exaca-omp`。
```
# Kokkos（GPU）。CPU ビルドは -D Kokkos_ENABLE_OPENMP=ON のみ（+ ホスト arch）
cmake -B build-kokkos -D CMAKE_BUILD_TYPE=Release -D CMAKE_INSTALL_PREFIX=$KOKKOS_PREFIX \
  -D Kokkos_ENABLE_CUDA=ON -D Kokkos_ARCH_<ARCH>=ON [-D Kokkos_ENABLE_OPENMP=ON]
cmake --build build-kokkos -j && cmake --install build-kokkos
# ExaCA
cmake -B build -D CMAKE_BUILD_TYPE=Release -D CMAKE_PREFIX_PATH=$KOKKOS_PREFIX -D CMAKE_INSTALL_PREFIX=$EXACA_PREFIX
cmake --build build -j && cmake --install build
```
- 実行ファイル: `$EXACA_PREFIX/bin/ExaCA`（ExaCA 2.1.0 README の例は `build/install/bin/ExaCA`）。実行: `mpiexec -n <N> ExaCA input.json`（同 README）。
- tested バックエンド（同 README）: Serial / OpenMP / Threads / CUDA / HIP。SYCL は tested 一覧に無い（使う場合は別途確認）。
- 手順は承認を得てから実行。ビルドは `submit.sh` ではなく対話・ビルド用 queue（クラスタの規約に従う）。Spack（`spack install exaca +cuda cuda_arch=<N>`）が使えるならそれも可（要確認）。
- ExaCA の version（git hash / タグ）・Kokkos の version・`CMakeCache.txt` を `environment.yaml` の `code.build` に記録。**ビルド後に version を変えると既存 exp との比較が崩れる** → version を変えたら別エントリ（別 install）にする。

## バックエンド別の違い
| | CPU（OpenMP / Serial / Threads） | GPU（CUDA, NVIDIA） |
|---|---|---|
| ビルド | Kokkos OpenMP + ホスト arch | CUDA + `Kokkos_ARCH_*`（型番ごとに別ビルド） |
| 資源 | `ncpus`・`mpiprocs`（・`ompthreads`） | `ngpus`、1 rank = 1 GPU が基本（要確認） |
| 上限 | ホストメモリ | **デバイスメモリ（型番で違う）**。超過は `bad_alloc`/Kokkos 確保エラー |
| 乱数・再現 | 並列数で乱数列が変わる | バックエンド・型番・並列数で変わり得る。差は V7（統計的一致） |

`environment.yaml` の構造（`code.build` に backend/kokkos_arch/mpi/json_lib、`hardware.gpu` に型番ごとの `{model, compute_cap, memory_gb, count_per_node, queue}`）。`memory_gb`（数値、GiB 想定）は `ca.gpu.memory_fit`（`ca_guard.py memfit`）が読む。

## 動作確認（smoke test）
- 付属の `examples/Inp_DirSolidification.json`（README の例）で、**ビルドした型番ごとに** 1 job 投入。正常終了と出力ファイルを確認し、`resources_used` を記録。
- 領域を 2 段階以上変えて時間・メモリを実測（GPU は小領域で起動オーバーヘッドが支配的）。デバイスメモリから**型番ごとの領域上限（セル数）**を見積もる。
- GPU と CPU で同じ小領域の QoI を比較（大きく違えば環境不良）。

## plan への引き継ぎ
- `system.backend`・`kokkos_arch`・version は `environment.yaml` のエントリと一致させる。**exp は 1 つのビルド（型番）に固定**し、領域上限と `params.ranks`／`gpus` はそのエントリから決める。
- 型番混在の queue に投げると別型番に当たって arch 不一致で失敗する → job の資源に型番指定（ノードプロパティ等、要確認）を入れる。

## `simsetup.py run` の使い方
```
uv run python scripts/simsetup.py run --workspace <ws> --exaca-version <tag> --kokkos-version <tag> [--prefix <dir>] [--build-dir <dir>] [--show-scripts]            # dry-run（既定。何も書かない）
uv run python scripts/simsetup.py run --workspace <ws> --exaca-version <tag> --kokkos-version <tag> --apply            # environment.yaml・hook・.simwb/setup/（ビルド・smoke スクリプト）を書く
uv run python scripts/simsetup.py run ... --apply --execute   # 生成したスクリプトも実行（別指定。承認後のみ）
```
- version 未指定は exit 2（推測しない）。型番ごと（`Kokkos_ARCH_*`）に build・smoke スクリプトを生成し、`unknown(...)` の arch は生成しない。
- 順序: dry-run で plan 提示 → 承認 → `--apply`（hook 配置を含む）→ `.simwb/setup/*.sh` の実行（または `--execute`）→ smoke test → `environment.yaml` 記録（`setup-environment` の S1–S5）。
