# CFD の環境整備

前提（研究室）: 中心は **FLOW-3D（熱流体、商用ライセンス）**。OpenFOAM（OSS）・Fluent（商用）は既存記述に従う。GPU は NVIDIA のみ（型番混在）。**FLOW-3D・Fluent はインストールしない**（ライセンス・所在・version の調査と smoke test のみ）。ソルバー実行ファイル・ライセンスサーバ・GPU ソルバーの有無は**要確認**。

## 調査（読み取りのみ）
`simenv.py` が PBS・module・GPU・MPI・ネットワークを自動調査し、`cfd_env.py` が PATH 上の `flow3d*` 候補、`simpleFoam`/`interFoam`/`fluent` の所在、環境変数の有無（`WM_PROJECT_VERSION` のみ値）を出す。FLOW-3D の実行ファイル名・version コマンドはサイト依存で自動調査しない。手で確認:
1. FLOW-3D: install パス・version（モジュール名/インストールディレクトリ名）、実行ファイル（solver）名、ライセンスサーバ（ホスト・ポート。環境変数/ライセンスファイルの所在）と**同時利用数**、GPU ソルバー ビルドの有無と対応 GPU。
2. OpenFOAM: `WM_PROJECT_VERSION`（ESI と Foundation で系統が違う）、bashrc の `source` 方法、MPI ビルド。
3. Fluent: ライセンス（`ANSYSLMD_LICENSE_FILE`）、version、`fluent -g` でのバッチ起動の可否（要確認）。
4. GPU 型番・compute capability: `nvidia-smi --query-gpu=name,compute_cap,memory.total --format=csv`（GPU ノード上、型番ごと）。

## ビルド手順（OSS: OpenFOAM のみ・骨子）
ビルド済み module があればそれを使う。無ければ公式 install 手順（ESI/Foundation のいずれかに固定。要確認）に従い承認後にビルド。version・MPI を `environment.yaml` の `code.build` に記録。商用コードは対象外。

## バックエンド別の違い
| | CPU（MPI/OpenMP） | GPU（NVIDIA） |
|---|---|---|
| FLOW-3D | solver の MPI/OpenMP ビルド（要確認） | GPU ソルバー（有無・対応モデルは要確認。対応しない物理モデルあり得る） |
| OpenFOAM | `mpirun <solver> -parallel` | 標準では CPU |
| Fluent | `-t<N>` | GPU ソルバーは version 依存（要確認） |
| 注意 | | ライセンス数が並列・同時 job 数を制限。GPU 無し環境は CPU で進める（`ngpus` を入れない） |

## 動作確認（smoke test）
- `templates/type/flow3d/` のチェックリストに従う最小ケース（粗い格子・短時間）、または `templates/type/openfoam/system`・`templates/type/fluent/run.jou` を `submit.sh` で 1 job 投入。ライセンス取得、正常終了、残差/収支が出ること、`resources_used` を記録。
- 並列 1 と N、GPU ビルドがあれば GPU/CPU で結果の一致を確認。

## plan への引き継ぎ
- `system` に コード・version・バックエンド・ライセンス数の上限・使うソルバー実行ファイルを記録。exp は 1 つの version に固定。
- 格子規模の上限は smoke test の実測（メモリ・時間）から。ライセンス数から同時 job 数を決める。
