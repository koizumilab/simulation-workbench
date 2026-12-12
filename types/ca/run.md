# CA: run

出典の表記: 「2.1.0」= LLNL/ExaCA の release タグ 2.1.0（取得日 2026-12-12 時点の最新）。ファイルは README.md / examples/README.md / bin/run.cpp / src/*.hpp。**version 依存**の箇所は version を併記。他の version では再確認（`system.code.version` と同じ version でのみ結果を比較）。

## ビルド・バックエンド
- ExaCA は Kokkos + MPI + JSON（nlohmann/json。既定でビルド時に download、失敗する環境では別途ビルドして `CMAKE_PREFIX_PATH` に追加）+ CMake（2.1.0 README）。ビルドの手順・記録は `setup.md`。
- バックエンド: README の「tested」は Serial / OpenMP / Threads / CUDA / HIP（2.1.0）。SYCL は release note に device 表示の修正があるのみで tested に無い（使うなら要確認）。**Kokkos の arch フラグは実行するハードウェアに一致させる**（README 2.1.0）。ビルド時に決まるため、バックエンド・arch・version は `<workspace>/environment.yaml` の `code.build` / `code.version` から取り、`system.backend`・`kokkos_arch`・`system.code.version` はそれと一致させる（値を md に埋め込まない）。
- 計算ノードでの `module load`・実行ファイルのパスは `submit.sh` に書く（`environment.yaml` の `modules`・`code.path`）。

## 実行コマンド
```bash
mpiexec -n <N> ExaCA input.json > log.exaca 2>&1    # README 2.1.0 の例は `mpiexec -n 1 ./build/install/bin/ExaCA examples/Inp_DirSolidification.json`
```
- 入力ファイルは引数 1 つ（無いと `Error: Must provide path to input file on the command line.`、bin/run.cpp 2.1.0）。Finch 連成は別実行ファイル `Finch-ExaCA`（`ExaCA_ENABLE_FINCH=ON`、Finch の入力を先に渡す。本種別の対象外）。
- MPI rank と GPU の対応（1 rank = 1 GPU か）・rank 数の指定は README / examples に**記載なし**（2.1.0）→ **要確認**（smoke test で `Number of MPI ranks` と GPU の使用状況を実測して `environment.yaml` に記録）。MPI は「GPU aware if enabled」（README）。
- 作業ディレクトリは `runs/<n>/`（`submit.sh` 内で cd）。ExaCA は実行ログを**ファイルに書かない**（stdout のみ。2.1.0 CAprint.hpp）ので、`log.exaca` は submit.sh のリダイレクト名（`ca_check.py` の既定の探索名の 1 つ。`--log` で指定可）。
- 資源: メモリは「セル数 × セルあたり変数」に比例。GPU はデバイスメモリが律速で、型番ごとの上限は `environment.yaml` の `hardware.gpu`（型番ごとの `memory_gb`）から取る。ガードレール `ca.gpu.memory_fit`（`ca_guard.py memfit`）が「領域セル数 ÷ rank 数 × `V0.bytes_per_cell` ≤ 1 GPU のメモリ」を判定する。**`V0.bytes_per_cell` の既定は null**（ExaCA 公式に値の記載なし。version 依存）→ smoke test で領域 2 段階以上の実測（`nvidia-smi` / `resources_used`）から求め、metadata.yaml `verification.thresholds` に書く。null・`environment.yaml` なし・`memory_gb` 不明は UNKNOWN（人が確認）、GPU 無し/CPU バックエンドは対象外。「1 rank = 1 GPU・Y 方向に均等分割」の仮定は要確認。
- GPU メモリ不足時のエラー文言は ExaCA のソースに処理がなく（ExaCA 自体は確保失敗を捕捉しない）、Kokkos / CUDA 側の文言になる → **要確認**（再現して `ca_patterns.py` の rules に追加）。それまで `std::bad_alloc`・Kokkos の例外は resource/memory か software で人が確認。
- 資源は小領域・短時間の試験で `resources_used` を実測してから本番。GPU 数・ncpus は PBS の指定に合わせる（`core/references/pbs.md`）。

## 標準出力・ログの文言（2.1.0）
| 文言 | 意味 | 出典 |
|---|---|---|
| `ExaCA version: …` / `ExaCA commit: …` / `Kokkos version: …` / `Number of MPI ranks = N` | 起動時（rank 0）。version・commit を記録 | bin/run.cpp |
| `Layer N finished solidification` | 層ごとの凝固完了（進行の監視に使える） | src/CAprint.hpp |
| `Having run with = N processors` / `Output written at cycle = …` / **`Total time = …`** | 終了時の timer 出力（rank 0）。`ca_patterns.py` の既定の終了マーカーは `Total time = ` | src/CAtimers.hpp |
| `Error: …`（`what():` の後） | 入力検証（`std::runtime_error`）。例: `Domain will not fully solidify …`、`Conflicting substrate input parameters detected`、`Substrate filename must be a vtk file`。`ca_patterns.py` の既定 rule で input / parameter | src/CAinputs.hpp |
| `Warning: …` / `Note: …` | 非推奨キー等（`MeanSize`、`PowderDensity`、`PowderFirstLayer`、層指定の重複）。結果は変わり得る → 内容を確認 | src/CAinputs.hpp |
- ExaCA は `MPI_Abort` を使わず、main は例外を捕捉しない（2.1.0）。入力エラーの多くは rank 0 のみで throw される → 他 rank が待ち続けて walltime まで止まる可能性がある（ソースからの推測、実挙動は要確認）。timeout でログ先頭に `Error:` があれば input を疑う。
- 出力ファイルを開けたかの確認がない（CAprint.hpp 2.1.0）。`PathToOutput` が不正・末尾 `/` なしでも無出力で終わり得る → `ca_patterns.py` の `outputs` を必ず設定。

## 出力（2.1.0）
- `Printing` 節が無いと出力は実行ログ（JSON）のみ。`PathToOutput` + `OutputFile`（接頭辞。区切りは自動で入らない）が全出力の先頭（examples/README.md、CAprint.hpp）。
- **実行ログ** `<PathToOutput><OutputFile>.json`（rank 0。src/CAinputs.hpp `printExaCALog`）: `ExaCAVersion`・`ExaCACommitHash`・`KokkosVersion`・`NumberMPIRanks`・`Domain`（Nx, Ny, Nz, CellSize, TimeStep …）・`Nucleation`・`Decomposition` 等。version・並列数・領域の実測記録に使う（V7）。
- **VTK**: 層途中 `<base>_layer<N>[…]_<count>.vtk`、層後 `<base>_layer<N>[…].vtk`（最終層は `<base>[…].vtk`）、層のみ `…_layeronly.vtk`、方位差 `…_Misorientations…vtk`。`PrintBinary` で ASCII/big endian binary（既定 ASCII）。時系列 `<base>_layer<N>.vtk.series`（JSON 形式の内容）。
- 他: `<base>_FrontUndercooling.csv`（Directional、`PrintFrontUndercooling`）、`<base>_ExaConstit.csv`（FromFile、`PrintExaConstitSize`）。出力フィールド名（GrainID, LayerID, PhaseID, GrainMisorientation, MeltTimeStep 等）の一覧は top-level README（`Fields`）。
- 粒 ID 配列を `ca_grains.py` / `ca_guard.py` の `read_grid` で読める形（grid2d / flat / points）にするには VTK からの変換が要る（変換手順は要確認。ExaCA 付属の `ExaCA-GrainAnalysis`（`analysis/`、入力: 解析用 input と拡張子なしの出力名）の出力、または外部ツール）。pole figure は Matlab+MTEX が必要（README 2.1.0）。
- 完全性検査の対象は `ca_patterns.py` の `outputs`（または `--patterns JSON`）: 例 `{"outputs": ["<OutputFile>.json", "<OutputFile>*.vtk"]}`。

## extend / restart
- restart / checkpoint は README・examples/README に**記載なし**（2.1.0）→ 要確認。**標準では再開不可として運用**: walltime 超過は途中結果が使えないので `fix-resources`（walltime を増やして新 run）。`ca_check.py` は timeout を既定 `fix-resources`（`--restartable` で `extend`）。
- 多層は層ごとの中間出力（`Interlayer`/`Intralayer`）があるが、それを入力として次の run を始める手段は記載なし → 層ごとの分割投入は不可として 1 ジョブで全層（要確認）。
- run は上書きしない。fix/rerun は新 run ディレクトリ。job には差分だけ。

## 監視
- stdout の `Layer N finished solidification`（多層）、`qstat` の `resources_used`。
- 完走後に `uv run python scripts/ca_check.py runs/<n> [--temperature ... --grains ...]`（check）。
