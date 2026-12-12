# 未確定事項: phasefield

件数: 80
コード: MICRESS, MOOSE, PRISMS-PF, OpenPhase, 自作コード, その他

## setup.md

- `types/phasefield/setup.md:3` 前提（研究室）: 中心は **MICRESS（商用）**。MOOSE（OSS）は既存記述に従い併記。GPU は無い前提（**要確認**）。**MICRESS はインストールしない**（ライセンス・所在・version の調査と smoke test のみ）。実行ファイル・ライセンス・MPI/OpenMP 対応は**要確…
- `types/phasefield/setup.md:8` 2. 熱力学データベース連携（TDB・ライブラリ）の所在と version（`pf_tdb.py` で検査。MICRESS のカップリング設定は要確認）。
- `types/phasefield/setup.md:9` 3. MOOSE: 導入方法（conda/ソース）、アプリ名（`<app>-opt`）、version（`--version`。要確認）、使うモジュール。
- `types/phasefield/setup.md:10` 4. GPU: 無い前提。もし GPU ノードがあっても MICRESS が使うかは要確認（`nvidia-smi` は参考のみ）。
- `types/phasefield/setup.md:18` MICRESS / OpenMP 等（要確認） / 無い前提（要確認）
- `types/phasefield/setup.md:19` MOOSE / `mpiexec <app>-opt -i` / 標準では CPU（要確認）
- `types/phasefield/setup.md:24` 並列数を変えて結果が一致するか確認（MICRESS は version・並列で一致する範囲を要確認）。

## properties.md

- `types/phasefield/properties.md:15` interface_mobility / m^4/(J s) / `kinetics.mobility`（定義は version で要確認） / T 依存（活性化型） / 文献・推定 / 必須
- `types/phasefield/properties.md:30` 界面エネルギー・モビリティは文献間のばらつきが大きく、定義（モビリティの次元・基準、界面エネルギーの方位平均か）が出典で異なる。MICRESS 内部の定義との対応は要確認。

## overview.md

- `types/phasefield/overview.md:20` MICRESS の特徴（要確認項目は各 md 節）

## plan.md

- `types/phasefield/plan.md:46` **GPU 有無**: MICRESS・MOOSE は標準で CPU 前提。GPU の有無・種類で結果が変わる構成（GPU 対応コードの採用時）は同じ exp 内で統一する（要確認）。

## input.md

- `types/phasefield/input.md:7` …/property_name`）。雛形は新名称。使う version で `--check-input` を通して確認（要確認事項）。…
- `types/phasefield/input.md:39` **注意**: キーワード・節名・ファイル拡張子は MICRESS の version で異なり（version 依存）、ここでは確証のあるもののみ書く。**要確認**は実 .dri・マニュアルで埋める（`templates/type/micress/dri_checklist.md` の「.dri キーワード/節」欄…
- `types/phasefield/input.md:45` 主要セクション（概念。キーワード・順序は要確認）
- `types/phasefield/input.md:57` **数値界面幅は格子点数で指定**する（物理幅ではない）。物理界面エネルギー・モビリティとの関係は version・設定（薄界面補正の有無）で変わるため、採用値と根拠を記録し V2 で収束を確認する。点数の推奨値はマニュアルで確認（要確認。`V2.interface_cells_min` は経験則）。

## run.md

- `types/phasefield/run.md:3` コマンド・module・バックエンド・資源の上限は `environment.yaml` と `setup.md` から取る。MICRESS・MOOSE は CPU 前提で、GPU の有無は結果に影響しない想定（GPU 対応コードを使う場合は同じ exp 内で統一。要確認）。
- `types/phasefield/run.md:13` 資源: MOOSE は自由度/プロセスが少なすぎると並列効率が落ちる（目安は数千〜1 万自由度/プロセス、要確認）。3D は要素数 × 変数数でメモリを見積もり、小さい試験（短い end_time）で `resources_used` を実測してから本番を投入。
- `types/phasefield/run.md:17` 実行は driving file を渡すバッチ実行。**コマンド書式・オプションはversion・インストールで要確認**（`<MICRESS 実行ファイル> <.dri>` 形式かどうか等）。`submit.sh` は core のテンプレートから生成（module/環境・ライセンス変数の設定、`cd $PBS_O_…
- `types/phasefield/run.md:19` **ncpus**: 並列化の方式・スレッド数指定は version で要確認。小さい試験で `resources_used`（walltime, mem）を実測してから本番。3D はメモリ（格子点数 × 相数 × 成分数）を見積もる。
- `types/phasefield/run.md:20` **時間刻み**: 自動制御が基本。履歴（刻みの推移・縮小回数）はログに出る設定にする（出力文言は要確認）。刻みが極小に張り付く run は止めて fix（Δx・界面幅・核生成・温度場の入力を疑う）。
- `types/phasefield/run.md:21` **restart**: restart ファイルの出力設定・再開方法（.dri のどこで指定するか、ファイル名・拡張子）は要確認。長時間計算は walltime 内で保存し、extend は `runs[].restart_from` を記録。再開前後で相分率・温度・時刻が連続すること、再開時に .dri を変えない…
- `types/phasefield/run.md:22` 出力（結果ファイル群・ログ・表形式出力）の名前・拡張子は version で異なる（要確認。チェックリスト 8 節に実名を記録）。表形式出力は `pf_scheil.py --export-csv` で CSV 化して V5 に使う。
- `types/phasefield/run.md:30` MOOSE: `[Outputs] checkpoint = true`（間隔は `time_step_interval` など。wall-time 基準の間隔指定は version による → 要確認）→ `--recover`。別の run ディレクトリで再開する場合は前 run の `*_cp` を新 run へ…

## check.md

- `types/phasefield/check.md:50` …`scripts/pf_patterns.py` の docstring）。**MICRESS の既定パターンは未検証（要確認）**: 終了マーカー・ステップ行が未設定の間、V0 は終了マーカーなしでは unknown（Exit_status=0 かつ `--t-end` 到達なら pass）、V1 は unknow…
- `types/phasefield/check.md:61` **MICRESS（文言はすべて要確認。下表の空欄を実ログで埋めて `--patterns` JSON にする）**:
- `types/phasefield/check.md:63` 確認 / ログの文言（要確認） / 失敗時の分類
- `types/phasefield/check.md:89` 線形化状態図: 温度・組成が線形化範囲内（範囲外の警告ログ、または入力と run の温度範囲の比較）。TQ 連携: 呼び出し失敗・収束失敗のログ件数 0。いずれも文言は要確認（`rules` に追加）。
- `types/phasefield/check.md:116` スピノーダル・粗大化: 領域が最速波長 λ_max（`pf_params.py --c0`）に対し十分大きく（目安 ≥ 10 λ_max、経験則・要確認）、粗大化の終盤は粒径 ≪ 領域（有限サイズで指数が見かけ上低下）。
- `types/phasefield/check.md:139` 判定: 既定は帯判定（`V5.scheil_band_tol`）。固相拡散が無視できる条件（Scheil 的）は `--ref scheil` と `V5.scheil_rmse_max`。fail → physical/nonphysical（要確認: 線形化範囲・k・ml・c0・拡散係数・冷却速度）。
- `types/phasefield/check.md:141` 表形式出力は `pf_scheil.py --export-csv` で CSV 化（列名・区切りは MICRESS の出力で要確認。`--T-col/--fs-col/--fl-col` は名前か 0 始まり番号）。
- `types/phasefield/check.md:150` …stwald 熟成、3: デンドライト凝固、4: 弾性連成析出、7: MMS、8: 核生成）は PFHub 公式ページで要確認。仕様（式・パラメータ・初期条件・提出 metric）を一字一句そのまま使う。…
- `types/phasefield/check.md:157` ノイズ・ランダム IC は seed を job.yaml に記録し、並列数を変えて同一結果になるか確認（MOOSE の `RandomIC` の並列依存性は要確認）。
- `types/phasefield/check.md:166` 自由エネルギーが増加（`V5.energy_increase_rel`） / Δt 過大・不安定スキーム・AMR 投影・ノイズ / Δt↓、安定化スキーム、ノイズ有無の確認 / numerical/instability（要確認） / fix-input
- `types/phasefield/check.md:181` 外部温度場と熱力学データの不整合（液相線・固相線・潜熱） / 熱解析と線形化/TQ の物性差 / 物性を揃える（`input.md` 熱履歴節） / physical/nonphysical（要確認） / redesign
- `types/phasefield/check.md:186` MICRESS: ACCESS e.V. 提供のマニュアル・サポート資料（version ごとの .dri キーワード・出力・推奨界面幅は要確認）、Steinbach et al., Physica D 94, 135 (1996)（多相場）

## analyze.md

- `types/phasefield/analyze.md:13` **MICRESS**: 表形式出力（相分率・温度・時刻）→ `pf_scheil.py --export-csv` で CSV 化。場の出力形式・ビューアは version で要確認（チェックリスト 8 節に記録）。再開した run は連結して時刻重複を除く（`simwb.py concat`）。

## scripts/

- `types/phasefield/scripts/pf_check.py:10` ログ文言は pf_patterns.py の既定（コード別）+ --patterns JSON。MICRESS の既定は未検証（要確認）
- `types/phasefield/scripts/pf_check.py:63` out, notes, fails = [], [f"code={code}" + ("（MICRESS 既定パターンは未検証・要確認）" if code == "micress" and not override else "")], []
- `types/phasefield/scripts/pf_check.py:92` notes.append(f"V0 要確認（warn 規則）: {rule['detail']} — {msg}")
- `types/phasefield/scripts/pf_check.py:109` f0.append(sc.Failure("unknown", "", "終了マーカー・到達時刻が不足。ログから原因を特定できない（要確認）", f"{log}: " + "; ".join(probs)))
- `types/phasefield/scripts/pf_common.py:122` "numerical", "instability", "F が増加（要確認: Δt 過大・離散化・AMR 投影・ノイズ/外部仕事の有無）", f"{col}: 最初の増加は {inc[0][1] + 1} 点目"))
- `types/phasefield/scripts/pf_env.py:44` "note": "MICRESS の version・ライセンス・MPI/OpenMP・GPU 有無は手で確認（要確認）",
- `types/phasefield/scripts/pf_guard.py:8` .dri のキーワードは未確認（要確認）: --dri と --dri-patterns（pf_tdb.py）で差し替える。既定は metadata.yaml の components/phases を使う。
- `types/phasefield/scripts/pf_guard.py:105` ap.add_argument("--dri-patterns", help=".dri 抽出パターンの JSON（pf_tdb.py。キーワードは要確認）")
- `types/phasefield/scripts/pf_guard.py:218` return say(UNK, f"anisotropy_symmetry={n!r}: 2D の n 回対称（整数）のみ判定。3D 立方等は要確認で手動")
- `types/phasefield/scripts/pf_patterns.py:16` MICRESS の文言・既定は「要確認」: 実ログで確認して JSON で埋める（check.md の MICRESS 節の表）。
- `types/phasefield/scripts/pf_patterns.py:43` "detail": "MOOSE の ERROR（要確認: 入力検証エラーが多いが実行時エラーのこともある）", "severity": "fail"},
- `types/phasefield/scripts/pf_patterns.py:47` 要確認: 以下の MICRESS 固有パターンは未検証の汎用推測。実ログで確認して --patterns で上書きする。
- `types/phasefield/scripts/pf_patterns.py:48` "finished": [],        # 要確認: 正常終了を示す行（実ログから）
- `types/phasefield/scripts/pf_patterns.py:49` "step": None,          # 要確認: 時刻と時間刻みが出るログ行（名前付きグループ t, dt）
- `types/phasefield/scripts/pf_patterns.py:51` "cutback": [],         # 要確認: 時間刻み縮小・やり直しの行
- `types/phasefield/scripts/pf_patterns.py:59` "detail": "熱力学 DB/TQ 呼び出し失敗（要確認: DB・元素・相・温度範囲の不整合は input、TQ 内部異常は software に付け替え）"},
- `types/phasefield/scripts/pf_patterns.py:61` "subcategory": "license", "severity": "warn", "detail": "ライセンス取得失敗の疑い（要確認）"},
- `types/phasefield/scripts/pf_patterns.py:64` "detail": "線形化範囲外の疑い（要確認: 温度・組成が線形化状態図の範囲外）"},
- `types/phasefield/scripts/pf_patterns.py:66` "detail": "error/fatal を含む行（要確認: 内容で分類）"},
- `types/phasefield/scripts/pf_scheil.py:135` "固相率が Scheil/てこの帯と不一致（要確認: 線形化範囲・k・ml・c0 の入力、拡散係数、冷却速度、核生成・領域サイズ）", ev)
- `types/phasefield/scripts/pf_tdb.py:4` .dri: **MICRESS のキーワードは未確認（要確認）**。パーサは差し替え可能で、既定は何も抽出しない。

## templates/

- `types/phasefield/templates/micress/dri_checklist.md:17` 数値界面幅（格子点数） / 4 点前後が目安の記述あり（要確認）。V2 で収束を確認 / `params.interface_width_cells`
- `types/phasefield/templates/micress/dri_checklist.md:50` 異方性（種類・強度・軸） / 形式は version で異なる（version 依存）（要確認） / `params.anisotropy_strength`
- `types/phasefield/templates/moose_allen_cahn.i:6` 名称は MOOSE 2023 年末以降（expression / coupled_variables / property_name）。古い version は function / args / f_name（要確認）
- `types/phasefield/templates/moose_allen_cahn.i:36` int_width = 2.2   # 定義（tanh の係数との関係）は要確認 -> 初期後に pf_fit.py profile で実測幅を確認
- `types/phasefield/templates/moose_allen_cahn.i:83` type = TotalFreeEnergy      # f_loc + κ/2|∇η|²（要確認: version により引数名が異なる）
- `types/phasefield/templates/moose_cahn_hilliard.i:5` 名称は MOOSE 2023 年末以降（expression / coupled_variables / property_name）。古い version は function / args / f_name（要確認）
- `types/phasefield/templates/moose_cahn_hilliard.i:33` seed = 1             # job.yaml の seed と一致させる。並列数で乱数列が変わりうる（V7 要確認）
- `types/phasefield/templates/moose_cahn_hilliard.i:89` type = TotalFreeEnergy      # f_loc + κ/2|∇c|²（要確認: version により引数名が異なる）
- `types/phasefield/templates/pfhub_benchmark.md:19` 要確認

## guardrails.json

- `types/phasefield/guardrails.json:65` "summary": "入力で使う全元素・全相が TDB（ELEMENT/PHASE 行）に存在（.dri のキーワードは要確認: --dri-patterns で差し替え）",
- `types/phasefield/guardrails.json:387` "summary": "相分率の和 = 1（多相場の Σφ_i = 1）。列名は要確認（表形式出力の実列名に置換）",
- `types/phasefield/guardrails.json:392` "<相分率列 1（要確認）>",
- `types/phasefield/guardrails.json:393` "<相分率列 2（要確認）>"
- `types/phasefield/guardrails.json:404` "summary": "組織スケール（アーム間隔等）の桁が妥当（単位の取り違え・領域/時間スケールの誤りの検知）。列名は要確認",

## thresholds.json

- `types/phasefield/thresholds.json:6` "source": "経験則・要調整。時間刻み縮小・解の再計算（MOOSE: Solve Did NOT Converge、MICRESS: ログの時間刻み縮小の文言は要確認）の回数/全ステップ数",
- `types/phasefield/thresholds.json:24` "source": "経験則・要調整（10–90 幅内に 4–5 点以上。採用値は V2 の収束で決める）。MICRESS の「数値界面幅（格子点数）」の推奨値はversion・マニュアルで要確認",
- `types/phasefield/thresholds.json:31` "note": "F の 1 ステップ増加量/|F0|。MICRESS は全自由エネルギー列の有無を要確認"
- `types/phasefield/thresholds.json:36` "source": "経験則・要調整（非線形許容 nl_rel_tol に依存。陽解法では丸め程度、MICRESS は成分保存の精度を要確認）",
- `types/phasefield/thresholds.json:59` "source": "経験則・要確認（スピノーダルで領域 ≥ 10 λ_max）。人が判定する際の参照値（現状スクリプト未使用）"
- `types/phasefield/thresholds.json:64` "source": "経験則・要確認（デンドライト列の領域幅/一次アーム間隔。周期境界での量子化を避ける目安）。現状スクリプト未使用"
- `types/phasefield/thresholds.json:69` "source": "経験則・要調整（熱解析格子/MICRESS 格子の比。比が大きいと温度勾配・冷却速度が補間でなまる。系・補間法で要確認）",
- `types/phasefield/thresholds.json:117` "source": "経験則・要調整。凝固デンドライトのアーム間隔の桁の下限（急冷でも通常 0.1 µm 以上）。系・単位で要確認",

## elements.json

- `types/phasefield/elements.json:5` …れらを含むと Δt 制約が厳しくなり、準平衡（瞬時平衡）扱いにするかの判断が要る。B は母相により置換型的にも振る舞う（要確認）",…
