# FEM の環境整備

前提（研究室）: コードは **MOOSE（OSS）/ CalculiX（OSS）/ Abaqus（商用）**（`overview.md` 参照）。GPU は NVIDIA のみだが FEM の標準ソルバーは CPU 並列が中心（GPU 対応は要確認）。**Abaqus はインストールしない**（ライセンス・所在・version の調査と smoke test のみ）。

## 調査（読み取りのみ）
`simenv.py` が PBS・module・GPU・MPI・ネットワークを自動調査し、`fem_env.py` が `ccx -v` の version、`*-opt`（MOOSE アプリ）・`abaqus` の**所在**、環境変数（`MOOSE_DIR`, `LM_LICENSE_FILE` 等）の**有無のみ**を出す。手で確認:
1. MOOSE: 導入方法（conda 環境 / ソースビルド）、アプリ名（`<app>-opt`）、version（`<app>-opt --version`。要確認）、使う物理モジュール（`--modules` 相当のビルド対象）。
2. CalculiX: ソルバー（`ccx`）の version と並列 version か（`OMP_NUM_THREADS` で スレッド並列。要確認）。
3. Abaqus: ライセンスサーバ・同時利用トークン数（`abaqus licensing` 系。要確認）、version、`abaqus_v6.env`（並列設定）の所在。
4. メッシャ・ポストの有無（gmsh, ParaView）。

## ビルド手順（MOOSE・OSS 骨子。要確認: 公式手順は version で変わる）
公式 MOOSE Getting Started（conda 配布）に従い環境を作る。アプリのビルドは `make -j` で `<app>-opt`。CalculiX はソースビルドまたは配布物（要確認）。ビルドは承認後。version・アプリ名・ビルド対象モジュールを `environment.yaml` の `code.build` に記録。

## バックエンド別の違い
| | CPU（MPI/OpenMP） | GPU |
|---|---|---|
| MOOSE | `mpiexec <app>-opt -i` | 標準では CPU。GPU 対応は PETSc 等の設定依存（要確認） |
| CalculiX | スレッド並列（`ccx`） | 標準では未対応（要確認） |
| Abaqus | `cpus=<N>`（トークン消費） | GPU 対応は version・ソルバー依存（要確認）。**ライセンストークンが並列数を制限** |
GPU 無しで進めるのが既定。`resources` に `ngpus` を入れない。

## 動作確認（smoke test）
- `templates/type/moose_static.i` / `calculix_static.inp` / `abaqus_static.inp`（いずれも `templates/type/`）（使うコードのもの）の最小メッシュを `submit.sh` で 1 job 投入。正常終了、反力等の既知値（解析解）と一致、`resources_used` を記録。
- 並列 1 と N で結果が一致するか確認。Abaqus はライセンス取得に失敗しないか（待ちになる場合は walltime に注意）。

## plan への引き継ぎ
- `system` に コード・version・（MOOSE は）アプリ名とモジュール・並列設定を記録。exp は 1 つのビルドに固定。
- Abaqus は同時投入 job 数をトークン数で制限。
