# CA: run（P5）

## ビルド・バックエンド
- ExaCA は Kokkos ベース（CMake。ビルドオプション名・Kokkos 版・必要ライブラリ（MPI・JSON ライブラリ）は版で異なる、要確認）。バックエンド: Serial / OpenMP（CPU）/ CUDA・HIP・SYCL（GPU）。ビルド時に決まるため `system.backend` と版（git hash）を記録。
- 計算ノードでの `module load`・実行ファイルのパスは `submit.sh` に書く。

## 実行コマンド例（要確認）
```bash
mpirun -np <N> ExaCA input.json > log.exaca 2>&1        # CPU/MPI。GPU は 1 rank あたり 1 GPU が基本（要確認）
OMP_NUM_THREADS=<T> OMP_PROC_BIND=spread ExaCA input.json   # OpenMP の場合
```
- 作業ディレクトリは `runs/<n>/`（`submit.sh` 内で cd）。ログは `log.exaca`（`ca_check.py` の既定の探索名の 1 つ。`--log` で指定可）。
- 資源: メモリは「セル数 × セルあたり変数」に比例（GPU はデバイスメモリが律速。`std::bad_alloc`/Kokkos の確保エラーは resource/memory か software、要確認）。小領域・短時間の試験で `resources_used` を実測してから本番。GPU 数・ncpus は PBS の指定に合わせる（`core/references/pbs.md`）。

## 出力（名前・形式は要確認）
- 粒 ID（セルごと）、層 ID、結晶方位・粒の統計、実行条件のサマリ（JSON 等）、可視化用 VTK。後処理: ExaCA 付属の解析ツール（粒統計・極点図・IPF 用出力。名称・入力は要確認）または `scripts/ca_grains.py`、外部の EBSD 解析ソフト。
- 完全性検査の対象ファイル名は `scripts/ca_patterns.py` の `outputs`（または `--patterns JSON`）に設定。

## extend / restart
- ExaCA に実行途中からの restart があるかは要確認。**標準では再開不可として運用**: walltime 超過は途中結果が使えないので `fix-resources`（walltime を増やして新 run）。`ca_check.py` は timeout を既定 `fix-resources`（`--restartable` で `extend`）。
- 多層は層ごとに分割投入できるか（層間の状態引継ぎの出力・入力の有無）を実版で確認。できないなら 1 ジョブで全層。
- run は上書きしない。fix/rerun は新 run ディレクトリ。job には差分だけ。

## 監視
- ログ末尾の進行表示（層・時刻・凝固率のような行があるか、要確認）、`qstat` の `resources_used`。
- 完走後に `uv run python scripts/ca_check.py runs/<n> [--temperature ... --grains ...]`（P6）。
