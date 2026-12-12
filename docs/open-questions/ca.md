# 未確定事項: ca

件数: 61
コード: ExaCA
基準 version: ExaCA 2.1.0

## setup.md

- `types/ca/setup.md:3` … で明示指定する**（未指定は推測せず停止、exit 2）。version で変わる箇所と README に無い事項は「要確認」。…
- `types/ca/setup.md:10` MPI / 必須 / GPU ビルドは **GPU-aware MPI**（要確認: クラスタの MPI が対応か）
- `types/ca/setup.md:18` …able --all | grep mpi_built_with_cuda_support`（Open MPI の場合、要確認）。…
- `types/ca/setup.md:19` 3. `qstat -Q` / `pbsnodes -a`: GPU 資源名（`ngpus` 等）、GPU ノード用 queue、**型番を指定する資源・ノードプロパティの有無**（要確認）。
- `types/ca/setup.md:29` 10.0 / 12.0 / `BLACKWELL100` / `BLACKWELL120` / B200 / RTX 50xx（compute capability は要確認）
- `types/ca/setup.md:30` …4.0.00、ADA89 = 4.0.01、BLACKWELL100 = 4.6.01 は「対応追加」の記述からの推定（要確認。公式ドキュメントの arch 一覧は取得できず）。BLACKWELL120 は cmake にあるが追加 version を確認できず要確認。ExaCA README の例は Kokkos …
- `types/ca/setup.md:45` 手順は承認を得てから実行。ビルドは `submit.sh` ではなく対話・ビルド用 queue（クラスタの規約に従う）。Spack（`spack install exaca +cuda cuda_arch=<N>`）が使えるならそれも可（要確認）。
- `types/ca/setup.md:52` 資源 / `ncpus`・`mpiprocs`（・`ompthreads`） / `ngpus`、1 rank = 1 GPU が基本（要確認）
- `types/ca/setup.md:65` 型番混在の queue に投げると別型番に当たって arch 不一致で失敗する → job の資源に型番指定（ノードプロパティ等、要確認）を入れる。

## properties.md

- `types/ca/properties.md:10` interface_response_coefficients / m/s（V(ΔT) の係数列。次数・ΔT 単位は要確認） / `material.interface_response`。成長速度・CFL（`check.md` V1） / ΔT 依存（多項式）。組成依存 / LGK/KGT 等のモデル計算・CALPH…
- `types/ca/properties.md:28` 液相線/固相線: 平衡か非平衡（Scheil）か、組成（合金の公称組成か規格範囲か）、測定法（DSC の加熱/冷却、昇温速度）を必ず記録。文献間で数十 K 違いうる（具体幅は要確認）。ExaCA が参照する温度が平衡値か非平衡値かの扱いは要確認。
- `types/ca/properties.md:29` V(ΔT) 係数: 多項式の次数・ΔT の単位（K）・V の単位（m/s か μm/s か）・適用範囲を出典ごとに確認。範囲外の外挿は不可。合金種ごとの係数は出典の有無を先に確認し、無ければ「要確認」とする。

## overview.md

- `types/ca/overview.md:18` run（run-jobs） / 実行環境は `environment.yaml`、MPI/GPU、restart は標準では無い前提（要確認）→ walltime 見積り
- `types/ca/overview.md:26` **ExaCA の JSON キー名・ファイル名・ログ文言・単位は version 依存**（2.1.0 でも旧キーが deprecated 扱いのものがある）。確認できていないものは「要確認」とし、公式（LLNL/ExaCA の `examples/`・`examples/README.md`・`src/`）で埋める…

## input.md

- `types/ca/input.md:23` …ソースに明記が無い（A,B,C,D を Δt/Δx で正規化する実装なので V は長さ/時間、ΔT は K の想定。**要確認**）…
- `types/ca/input.md:44` … 形式のファイルもあるが `GrainOrientationFile` が受ける形式は 9 値ベクトル（他の形式の用途は要確認）。方位数が少ないと集合組織指標が離散化の影響を受ける。…
- `types/ca/input.md:49` 単位: x,y,z [m]、tm・tl [s] は公式（`examples/README.md`「meters and seconds are the units」）。cr [K/s] のみ公式未記載で、換算式からの推定（要確認）。実装は `round((x−xmin)/CellSize)`・`round(t/Time…
- `types/ca/input.md:56` キー名・型 / 使う version の `examples/` と照合（2.1.0: `StDev`、`TimeStep` 必須）。未知キーの扱い（警告かエラーか）は要確認

## run.md

- `types/ca/run.md:7` バックエンド: README の「tested」は Serial / OpenMP / Threads / CUDA / HIP（2.1.0）。SYCL は release note に device 表示の修正があるのみで tested に無い（使うなら要確認）。**Kokkos の arch フラグは実行するハード…
- `types/ca/run.md:15` MPI rank と GPU の対応（1 rank = 1 GPU か）・rank 数の指定は README / examples に**記載なし**（2.1.0）→ **要確認**（smoke test で `Number of MPI ranks` と GPU の使用状況を実測して `environment.yam…
- `types/ca/run.md:17` …N（人が確認）、GPU 無し/CPU バックエンドは対象外。「1 rank = 1 GPU・Y 方向に均等分割」の仮定は要確認。…
- `types/ca/run.md:18` GPU メモリ不足時のエラー文言は ExaCA のソースに処理がなく（ExaCA 自体は確保失敗を捕捉しない）、Kokkos / CUDA 側の文言になる → **要確認**（再現して `ca_patterns.py` の rules に追加）。それまで `std::bad_alloc`・Kokkos の例外は res…
- `types/ca/run.md:29` ExaCA は `MPI_Abort` を使わず、main は例外を捕捉しない（2.1.0）。入力エラーの多くは rank 0 のみで throw される → 他 rank が待ち続けて walltime まで止まる可能性がある（ソースからの推測、実挙動は要確認）。timeout でログ先頭に `Error:` があれ…
- `types/ca/run.md:37` 粒 ID 配列を `ca_grains.py` / `ca_guard.py` の `read_grid` で読める形（grid2d / flat / points）にするには VTK からの変換が要る（変換手順は要確認。ExaCA 付属の `ExaCA-GrainAnalysis`（`analysis/`、入力: 解…
- `types/ca/run.md:41` restart / checkpoint は README・examples/README に**記載なし**（2.1.0）→ 要確認。**標準では再開不可として運用**: walltime 超過は途中結果が使えないので `fix-resources`（walltime を増やして新 run）。`ca_check.py…
- `types/ca/run.md:42` 多層は層ごとの中間出力（`Interlayer`/`Intralayer`）があるが、それを入力として次の run を始める手段は記載なし → 層ごとの分割投入は不可として 1 ジョブで全層（要確認）。

## check.md

- `types/ca/check.md:17` 入力不備 / `what(): Error: …`（2.1.0 の入力検証。既定 rule で input/parameter）、ファイルが開けない・JSON パースエラー（文言は要確認）→ input。`MPI_Abort` は使われず他 rank が止まり得る → timeout でもログ先頭の `Error:` …
- `types/ca/check.md:19` 資源 / walltime（restart 記載なしのため `fix-resources`）、メモリ/GPU メモリ（ガード `ca.gpu.memory_fit`。GPU メモリ不足の文言は要確認）
- `types/ca/check.md:25` **全セル凝固**: 終了時に未凝固セルが残らない（`V1.unsolidified_fraction_max`。未凝固 ID の値は要確認、`--unsolidified-id`）。
- `types/ca/check.md:58` **解析モデル**: Hunt の CET（G·R·N0·ΔTn から G_c）を `ca_thermal.py rates` で計算し、CA の CET 位置（G, R の掃引）と比較。柱状先端過冷度 ΔTc=(aV)^(1/n) の a, n（KGT 等へのフィット）は合金ごとに文献で要確認。係数（0.617、φ …
- `types/ca/check.md:60` **ベンチマーク**: ExaCA 公式の例題（`examples/`、2.1.0 に `Inp_DirSolidification.json` 等）で正常終了・出力形式を確認（smoke test）。論文結果との定量比較は要確認。
- `types/ca/check.md:64` バックエンド（CPU/GPU）・MPI ランク数を変えると乱数列が変わり得る → 結果が V3 の SE 内（`V7.qoi_rel_diff_max`）で一致するか。ビット一致は要求しない（要確認）。
- `types/ca/check.md:72` `bad_alloc`・GPU メモリ確保エラー（文言は要確認） / 領域/セル数がメモリ超過（`ca.gpu.memory_fit` で事前判定） / resource / memory（または software / other） / fix-resources（領域・ランク数）
- `types/ca/check.md:85` 参考（文献・要確認含む）

## analyze.md

- `types/ca/analyze.md:4` …1.0 は VTK に GrainID・LayerID を含む）→ 単純配列への変換は利用者側。核生成粒の ID・列順は要確認（`ca_grains.py` docstring）。結果の比較は `system.code.version` が同じ exp 内でのみ。…

## scripts/

- `types/ca/scripts/ca_check.py:7` V0: PBS 層（classify_pbs）→ ログのルール（ca_patterns.py。ExaCA の文言は要確認）→ 終了マーカー（設定時）→ 出力ファイル
- `types/ca/scripts/ca_check.py:9` どちらの入力も無ければ unknown。ExaCA は標準で restart しない前提（要確認）→ timeout は既定 fix-resources
- `types/ca/scripts/ca_check.py:72` pbs.detail += "。ExaCA は標準で restart しない前提のため walltime を増やして再実行（要確認）"
- `types/ca/scripts/ca_check.py:114` f"出力検査={'実施' if pat['outputs'] else '未設定（要確認）'}"))
- `types/ca/scripts/ca_check.py:116` verdicts.append(sc.Verdict("V0", "unknown", "Exit_status 不明で終了マーカー未設定（ca_patterns.py/--patterns を要確認）"))
- `types/ca/scripts/ca_check.py:144` f1 = f1 or sc.Failure("input", "parameter", "未凝固セルが残る（温度データが領域を覆わない/終了時刻不足。要確認）",
- `types/ca/scripts/ca_env.py:11` 「Ada/Hopper/Blackwell 対応追加」の記述からの推定。BLACKWELL120 は追加 version を確認できず（要確認）。公式ドキュメントの arch 一覧は未確認
- `types/ca/scripts/ca_grains.py:9` 核生成粒の ID の符号・方位との対応（基板ファイル経由）・VTK/CSV の列順は公式 README で未確認（要確認）。既定 --exclude 0 の意味（未凝固/基板）も要確認。
- `types/ca/scripts/ca_grains.py:57` p.add_argument("--exclude", nargs="*", type=int, default=[0], help="粒として数えない ID（既定 0。未凝固/基板は要確認）")
- `types/ca/scripts/ca_guard.py:79` f"（{th.fmt('V0.bytes_per_cell')}）。1 rank = 1 GPU は要確認")
- `types/ca/scripts/ca_guard.py:106` return out(0 if fr <= lim else 1, f"{a.dir}: Hunt と正反対の判定 {bad}/{len(pts)}（{th.fmt('V6.cet_mismatch_frac_max')}）。係数・ΔTc は文献で要確認")
- `types/ca/scripts/ca_patterns.py:36` "category": "software", "subcategory": "other", "detail": "Kokkos/C++ 例外（GPU メモリ不足の可能性。要確認）",
- `types/ca/scripts/ca_patterns.py:39` "subcategory": "missing_file", "detail": "入力・材料・方位・温度ファイルが開けない（要確認）", "severity": "fail"},
- `types/ca/scripts/ca_patterns.py:41` "detail": "nan/inf（要確認: 出力の列名等の誤検出もあり得る）", "severity": "warn"},
- `types/ca/scripts/ca_setup.py:9` 値が不明な項目は `<要設定>`（スクリプトは未設定のままだと実行前に止まる）。setup.md の「要確認」は引き継ぐ。
- `types/ca/scripts/ca_setup.py:37` 非対話 bash では module が未定義のクラスタがある。初期化スクリプトの場所はクラスタ依存（要確認）
- `types/ca/scripts/ca_setup.py:41` command -v module >/dev/null 2>&1 || echo "警告: module コマンドが無い。module load は失敗し得る（要確認: module の初期化スクリプトの場所）" >&2
- `types/ca/scripts/ca_setup.py:68` "# 要確認: CUDA ビルドで ExaCA 側に Kokkos の nvcc_wrapper を CMAKE_CXX_COMPILER に指定する必要があるか（Kokkos の version による）。\n"
- `types/ca/scripts/ca_setup.py:69` "# 要確認: GPU-aware MPI（クラスタの MPI が CUDA 対応か。ompi_info --parsable --all | grep mpi_built_with_cuda_support）。\n")
- `types/ca/scripts/ca_setup.py:72` note = "# CPU ビルド: OpenMP。要確認: ホスト arch（NATIVE はビルドしたノードの CPU。計算ノードと違うなら明示の Kokkos_ARCH_*）。\n"
- `types/ca/scripts/ca_setup.py:84` echo "installed: $EXACA_PREFIX/bin/ExaCA（要確認: 実行ファイルの位置は ExaCA の version で変わり得る）"
- `types/ca/scripts/ca_setup.py:95` 要確認: 入力が参照する相対パス・出力先（ExaCA の example の仕様）。QUEUE・NCPUS は <要設定>。
- `types/ca/scripts/ca_setup.py:141` "description": f"{x}: Kokkos_ARCH_* の対応が無い。setup.md の表と使う Kokkos の version で確認（要確認）"})
- `types/ca/scripts/ca_thermal.py:14` cfl     (--vmax V | --coef A B C D --dT K) --cell-size dx --dt dt   V·dt/dx（V(ΔT)=AΔT³+BΔT²+CΔT+D、係数形は要確認）
- `types/ca/scripts/ca_thermal.py:101` print("# 係数・φ 依存・ΔTc の式は文献で要確認（check.md V6）")

## thresholds.json

- `types/ca/thresholds.json:15` "source": "V·dt/Δx の上限。経験則・要調整（ExaCA の推奨は要確認）"
