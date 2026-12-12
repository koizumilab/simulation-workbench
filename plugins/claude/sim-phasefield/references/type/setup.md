# Phase Field の環境整備

前提（研究室）: 中心は **MICRESS（商用）**。MOOSE（OSS）は既存記述に従い併記。GPU は無い前提（**要確認**）。**MICRESS はインストールしない**（ライセンス・所在・version の調査と smoke test のみ）。実行ファイル・ライセンス・MPI/OpenMP 対応は**要確認**。

## 調査（読み取りのみ）
`simenv.py` が PBS・module・GPU・MPI・ネットワークを自動調査し、`pf_env.py` が PATH 上の `micress` を含む実行ファイル候補、`*-opt`（MOOSE アプリ）の所在、環境変数の有無を出す。MICRESS の version コマンドは自動調査しない。手で確認:
1. MICRESS: install パス・version（module 名/ディレクトリ名）、実行ファイル名、ライセンス（形態・サーバ・同時利用数）、並列対応（OpenMP/MPI の有無・version）。
2. 熱力学データベース連携（TDB・ライブラリ）の所在と version（`pf_tdb.py` で検査。MICRESS のカップリング設定は要確認）。
3. MOOSE: 導入方法（conda/ソース）、アプリ名（`<app>-opt`）、version（`--version`。要確認）、使うモジュール。
4. GPU: 無い前提。もし GPU ノードがあっても MICRESS が使うかは要確認（`nvidia-smi` は参考のみ）。

## ビルド手順（OSS: MOOSE のみ・骨子）
公式 MOOSE Getting Started（conda 配布）に従い環境を作り、アプリを `make -j` で `<app>-opt` にビルド。ビルドは承認後。version・アプリ名・モジュールを `environment.yaml` の `code.build` に記録。MICRESS は対象外。

## バックエンド別の違い
| | CPU | GPU |
|---|---|---|
| MICRESS | OpenMP 等（要確認） | 無い前提（要確認） |
| MOOSE | `mpiexec <app>-opt -i` | 標準では CPU（要確認） |
| 注意 | ライセンス数が同時 job 数を制限 | GPU 無し環境として `ngpus` を入れない |

## 動作確認（smoke test）
- `templates/type/micress/dri_checklist.md` に従う最小ケース（小領域・短時間）、MOOSE は `templates/type/moose_allen_cahn.i` または PFHub ベンチマーク（`templates/type/pfhub_benchmark.md`）の小規模なものを `submit.sh` で 1 job 投入。ライセンス取得、正常終了、`resources_used` を記録。
- 並列数を変えて結果が一致するか確認（MICRESS は version・並列で一致する範囲を要確認）。

## plan への引き継ぎ
- `system` に コード・version・並列設定・TDB version を記録。exp は 1 つの version に固定。
- 領域サイズ・格子数の上限は smoke test の実測から。ライセンス数から同時 job 数を決める。
