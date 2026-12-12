# DFT の環境整備

前提（研究室）: コードは **VASP（商用ライセンス）/ Quantum ESPRESSO**（`overview.md` 参照）。GPU は NVIDIA のみ（型番混在）。**VASP はインストールしない**（ライセンス・所在・version の調査と smoke test のみ）。QE は OSS（ビルド骨子あり）。

## 調査（読み取りのみ）
`simenv.py` が PBS・module・GPU・MPI・ネットワークを自動調査し、`dft_env.py` が `vasp_*`・`pw.x` 等の**所在**と環境変数（`VASP_PP_PATH`, `ESPRESSO_PSEUDO` 等）の**有無のみ**（値は出さない）を出す。VASP・`pw.x` は引数なしで実行すると計算開始／入力待ちになるため**version は自動調査しない**。手で確認:
1. VASP: ライセンス（研究室の契約・利用可能なバージョン）、module 名または install パス、version（`OUTCAR` の先頭行 / module 名）、**ビルド種別**（std/gam/ncl、OpenACC GPU ビルド `vasp_gpu` か、MPI/OpenMP）。
2. 擬ポテンシャル: VASP の POTCAR（PAW 集合の version・格納先。`dft_potcheck.py` で検査）、QE の pseudo ディレクトリ（`ESPRESSO_PSEUDO` or `pseudo_dir`）と種類（SSSP/PseudoDojo 等）。
3. QE の version・ビルド: module 名または `pw.x` の出力ヘッダ（smoke test の出力から取得）。GPU 対応ビルドか（要確認）。
4. GPU 型番・compute capability: `nvidia-smi --query-gpu=name,compute_cap,memory.total --format=csv`（GPU ノード上、型番ごと）。

## ビルド手順（QE のみ・OSS 骨子。要確認: version・オプション名）
```
./configure --with-cuda=<CUDA_PATH> --with-cuda-cc=<NN> --with-cuda-runtime=<ver> --enable-openmp   # GPU ビルド。CPU ビルドは --with-cuda を外す
make pw -j
```
公式 install guide に従う。ビルドは承認後。version・configure 引数を `environment.yaml` の `code.build` に記録。VASP は組織のライセンス・サポート手順に従い、**本スキルでは扱わない**。

## バックエンド別の違い
| | CPU（MPI+OpenMP） | GPU（NVIDIA） |
|---|---|---|
| VASP | `vasp_std` 等 | OpenACC ビルド（要確認: 研究室のビルド有無） |
| QE | `pw.x` | CUDA 対応ビルド（要確認） |
| 資源 | `ncpus`・`mpiprocs`・`ompthreads` | `ngpus`（1 rank = 1 GPU が基本。要確認） |
| 注意 | | version・ビルドで対応する機能（ハイブリッド汎関数等）が違う。GPU 無し環境は CPU ビルドのみ |

## 動作確認（smoke test）
- 小さな系（`templates/type/INCAR`+`templates/type/KPOINTS.gamma`、または `templates/type/pw.in`、数原子・Gamma 点）を `submit.sh` で 1 job 投入。正常終了、SCF 収束、`resources_used` を記録。
- 同一入力を CPU/GPU 両ビルドで実行し、全エネルギーが閾値内で一致するか確認（GPU ビルドがある場合）。

## plan への引き継ぎ
- `system` に コード・version・ビルド種別・擬ポテンシャル集合（version）・並列設定（ranks/threads/gpus）を記録。exp は 1 つのビルドと擬ポテンシャル集合に固定（変えると全エネルギーが比較できない）。
