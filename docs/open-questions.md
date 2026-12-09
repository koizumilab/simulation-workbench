# 実ファイルで確認してほしい項目（「要確認」の一覧）

`types/` `lib/` `core/` の「要確認」を機械的に集めた（`grep -rn 要確認`）。コード別に、実ファイル・実版で確認する。確認できたら該当箇所の「要確認」を外す。

合計 318 件。

| 区分 | 件数 |
|---|---|
| VASP | 7 |
| Quantum ESPRESSO | 5 |
| LAMMPS / LIGGGHTS | 13 |
| GROMACS | 1 |
| YADE | 1 |
| Abaqus | 9 |
| MOOSE | 12 |
| CalculiX | 2 |
| OpenFOAM | 3 |
| Fluent | 3 |
| FLOW-3D | 15 |
| MICRESS | 24 |
| ExaCA | 75 |
| DFT 一般 | 24 |
| MD 一般 | 13 |
| DEM 一般 | 21 |
| FEM 一般 | 14 |
| CFD 一般 | 18 |
| Phase Field 一般 | 33 |
| 一般の閾値・共通 | 25 |

## VASP（7 件）

- `types/dft/elements.json:94` "source": "VASP PAW_PBE 標準 PP の ENMAX が約 400 eV（版で異なる。要確認）",
- `types/dft/elements.json:118` "source": "VASP 公式の推奨 POTCAR 一覧に半内殻入り（_sv/_pv）が載る元素（版で異なる。要確認）",
- `types/dft/plan.md:63` | 層状物質・分子結晶・吸着系 | vdW 補正（D3: VASP IVDW=11、D3-BJ: IVDW=12 / vdW-DF 系）。同一 exp 内で統一し `system.vdw` に記録。QE の指定は要確認（版依存） |
- `types/dft/run.md:21` - 資源の目安: VASP は NCORE=ノード内コア数の約数（例 4–8）、KPAR は k 点数の約数（メモリ増）。QE は `-nk` を k 点数の約数に、`-nd` は大きな系のみ。ハイブリッド（OMP）は QE/VASP のビルド依存（要確認）。
- `types/dft/thresholds.json:19` "note": "最大 SCF 反復数/NELM がこれ以上なら evidence に要確認を付ける（verdict は変えない）。VASP のみ"
- `types/dft/scripts/dft_guard.py:337` return say(True, "INCAR NELECT=%s で荷電系を明示（NELECT=%g、中性の電子数 %g）。補正の記録を要確認" % (inc["NELECT"], act, exp))
- `types/dft/scripts/dft_potcheck.py:63` ev.append("INCAR に GGA/METAGGA 指定あり（PP の生成汎関数 %s と整合するか要確認）" % "/".join(funcs))

## Quantum ESPRESSO（5 件）

- `types/dft/analyze.md:12` - 単位は eV, Å, kbar。QE は Ry・Ry/bohr を eV・eV/Å に換算（1 Ry = 13.605693 eV、1 Ry/bohr = 25.711 eV/Å）。QE の `! total energy` はスメアリング寄与（-TS）を含む自由エネルギー（要確認）。
- `types/dft/check.md:46` | `ERROR`（上記以外）、QE の他の `Error in routine` | 不明（要確認） | ログ確認 | software/other（自動） | report |
- `types/dft/check.md:48` | QE `S matrix not positive definite` / `cdiaghg`（要確認） | 原子が近すぎる・PP 不整合・ecut 不足 | 構造と ATOMIC_SPECIES 順を確認、diagonalization='cg' | input/parameter（自動） |
- `types/dft/check.md:49` | QE namelist 構文エラー（`read_namelists`, 要確認） | 入力の書式誤り | pw.in を修正 | input/syntax（自動） | fix-input |
- `types/dft/check.md:110` - **PP の転移性（V6）**: 使う PP で単体（または代表化合物）の格子定数・体積弾性率・必要なら磁気モーメントを計算し、参照値（実験・全電子計算）と比較。標準 PP と半内殻入り PP で差を見る（差が QoI の許容差を超えるなら半内殻入りを採用）。QE は SSSP の検証値・Pse

## LAMMPS / LIGGGHTS（13 件）

- `types/md/check.md:37` 観点は `references/core/physical-validity.md`、ルールは `guardrails.json` の `md.phys.*`（check ゲート）。LAMMPS の thermo を `md_extract.py runs/<n>/log.prod.lammps -
- `types/md/check.md:62` - 最小化の停止理由（LAMMPS `Stopping criterion = ...`）: `energy tolerance`/`force tolerance` のみ合格。`max iterations`・`max force evaluations`・`linesearch alpha is
- `types/md/check.md:67` - 保存量: NVE が使えない系（熱浴付き本計算）は GROMACS `Conserved-En.`（`gmx energy`）・LAMMPS `econserve`（thermo キーワード、版により要確認）の時系列でドリフトを見る。
- `types/md/check.md:127` | `Neighbor list overflow`（LAMMPS、自動・要確認） | `neigh_modify one` 不足・過密 | input / parameter | fix-input | `neigh_modify one/page`↑、重なりを確認 |
- `types/md/scripts/md_check.py:110` res.cand("unknown", "", "分類できない LAMMPS エラー（要確認）", ln, line)
- `types/dem/analyze.md:21` | ファブリック | 接触法線の異方性テンソル（要: 接触ダンプ。LIGGGHTS: `compute pair/gran/local`、LAMMPS: `compute pair/local` + `compute property/local`。granular で使えるか・出力列はバージョン依
- `types/dem/check.md:44` - **運動エネルギー比** 最終 KE/E_ref ≤ `V5.ke_ratio_max` で静的平衡。`dem_check.py --ke-col <列> --epot-col <基準エネルギー列>` または `--e-ref <J>`（総質量×g×高さなど）で V5 を判定（弾性エネルギーは自
- `types/dem/input.md:5` - 雛形（プラグイン内 `templates/type/`）: `in.dem.lammps`（LAMMPS）、`in.dem.liggghts`（LIGGGHTS）、`triaxial_yade.py`（YADE）。LAMMPS/LIGGGHTS の雛形は同名の変数ブロックを持ち、`STAGE=1
- `types/dem/input.md:9` 前提: GRANULAR パッケージ入りのビルド（`lmp -h`）。バージョンで構文が変わる箇所は要確認。
- `types/dem/input.md:28` | 接触力・配位 | `compute pair/local dist force ...` と `compute property/local patom1 patom2`（granular での対応可否と出力列は要確認）。LIGGGHTS の `compute pair/gran/local` 
- `types/dem/run.md:21` - `write_restart`/`read_restart`（LIGGGHTS/LAMMPS とも read_restart 後に材料・接触・壁・fix を再定義する。雛形 `in.dem.*` の STAGE=2 参照。LAMMPS で接触履歴が restart に残るかは要確認）。載荷の継続
- `types/dem/templates/in.dem.liggghts:2` # 実機未検証。構文・出力列は使用バージョンの manual で確認（要確認）。変数ブロックは LAMMPS 雛形 in.dem.lammps と同名。
- `lib/lammps/simlammps.py:27` # 新しい LAMMPS: " Time step : 1e-05"。入力エコー: "timestep 1e-5"（バージョン依存・要確認）

## GROMACS（1 件）

- `types/md/scripts/md_check.py:172` res.cand("unknown", "", "分類できない GROMACS 致命的エラー（要確認）", ln, line)

## YADE（1 件）

- `types/dem/templates/triaxial_yade.py:2` # 注意: 実機未検証。API は YADE バージョン（yade --version）の docs で確認（要確認）。

## Abaqus（9 件）

- `types/fem/check.md:20` - Abaqus `.sta` の列配置は版で異なり得る。パーサは「小数表記の連続 3 値 = 総時間・ステップ時間・増分時間」とみなす（要確認: 使用版で 1 度目視照合）。陽解法の `.sta` は増分行を解析できない場合がある。
- `types/fem/check.md:30` - PBS: Exit_status = 0。ただし Abaqus は解析失敗でも 0 を返すことがあり、**ログのマーカーを正とする**（要確認: 使用ラッパ）。
- `types/fem/check.md:51` | walltime 超過 / メモリ超過 / ライセンス取得失敗（Abaqus ライセンス待ち・不足を含む） | 資源・ライセンス不足（`pbs.log` と stdout の文字列。書式は要確認） | walltime・mem を調整 / ライセンス空きを確認して再投入 | resource /
- `types/fem/check.md:67` - **誤差推定**: ZZ（応力回復）誤差推定、Abaqus の誤差指標出力変数（名称・利用可否は版で要確認）、適応メッシュの指標。
- `types/fem/check.md:90` - **陽解法の判定閾値**（`fem_balance.py energy`、値は `thresholds.json`）: `V5.etotal_drift_rel`, `V5.allae_allie_max`（文献・社内基準で 1–10% と幅がある → 要確認）, `V5.allke_allie
- `types/fem/input.md:16` - メッシュ生成例: `gmsh templates/type/mesh_conv.geo -2 -setnumber h 1.0 -order 2 -format msh2 -o mesh_h1.0.msh`（`msh2` 形式は MOOSE の FileMeshGenerator・meshio 
- `types/fem/thresholds.json:10` "source": "経験則・要調整。陽解法の ETOTAL 変動/最大エネルギー（Abaqus 解析ユーザーガイドの 1% 目安に由来。版・要件で要確認）"
- `types/fem/thresholds.json:15` "source": "経験則・要調整。ALLAE/ALLIE（アワーグラス・人工ひずみエネルギー）。文献・社内基準で 1–10% と幅がある（要確認）"
- `types/fem/scripts/fem_guard.py:19` # Abaqus 要素名で、1 次の完全積分/定ひずみ（R=低減積分, I=非適合モード, H=ハイブリッド を含まない）。要確認: 他コードは element_order/integration で判定

## MOOSE（12 件）

- `types/fem/check.md:45` | MOOSE `DIVERGED_LINE_SEARCH` / `DIVERGED_MAX_IT` / `Solve Did NOT Converge` | 初期値・接線不整合・材料の非凸 | 初期値/dt 見直し、`-snes_test_jacobian` 等でヤコビアン検証（要確認: オプショ
- `types/fem/check.md:48` | MOOSE `*** ERROR ***`（ファイル不在以外） | 入力の誤り（実行時エラーの可能性もあり要確認） | メッセージのオブジェクト・パラメータを修正 | input / parameter（ファイル不在は missing_file） | fix-input | ○ |
- `types/fem/input.md:14` | `moose_static.i` | MOOSE 線形弾性（反力・最大 von Mises を CSV 出力）。ブロック名は版依存（要確認） |
- `types/fem/templates/moose_static.i:1` # MOOSE 線形弾性（準静的）の骨格。ブロック名は版で変わる: 旧 [Modules/TensorMechanics/Master]、新 [Physics/SolidMechanics/QuasiStatic]（使用版で要確認）。
- `types/phasefield/check.md:157` - ノイズ・ランダム IC は seed を job.yaml に記録し、並列数を変えて同一結果になるか確認（MOOSE の `RandomIC` の並列依存性は要確認）。
- `types/phasefield/input.md:6` - MOOSE の Kernel/Material 名は版で変わる（例: `DerivativeParsedMaterial` の `function/args/f_name` → `expression/coupled_variables/property_name`）。雛形は新名称。使う版で `
- `types/phasefield/run.md:11` - 資源: MOOSE は自由度/プロセスが少なすぎると並列効率が落ちる（目安は数千〜1 万自由度/プロセス、要確認）。3D は要素数 × 変数数でメモリを見積もり、小さい試験（短い end_time）で `resources_used` を実測してから本番を投入。
- `types/phasefield/run.md:28` - MOOSE: `[Outputs] checkpoint = true`（間隔は `time_step_interval` など。wall-time 基準の間隔指定は版による → 要確認）→ `--recover`。別の run ディレクトリで再開する場合は前 run の `*_cp` を新 r
- `types/phasefield/thresholds.json:6` "source": "経験則・要調整。時間刻み縮小・解の再計算（MOOSE: Solve Did NOT Converge、MICRESS: ログの時間刻み縮小の文言は要確認）の回数/全ステップ数",
- `types/phasefield/scripts/pf_patterns.py:43` "detail": "MOOSE の ERROR（要確認: 入力検証エラーが多いが実行時エラーのこともある）", "severity": "fail"},
- `types/phasefield/templates/moose_allen_cahn.i:6` # 名称は MOOSE 2023 年末以降（expression / coupled_variables / property_name）。古い版は function / args / f_name（要確認）
- `types/phasefield/templates/moose_cahn_hilliard.i:5` # 名称は MOOSE 2023 年末以降（expression / coupled_variables / property_name）。古い版は function / args / f_name（要確認）

## CalculiX（2 件）

- `types/fem/check.md:49` | CalculiX `*ERROR reading ...` / その他 `*ERROR` | 入力の構文エラー / 値の誤り（後者は要確認） | 該当カードを修正 | input / syntax・parameter | fix-input | ○ |
- `types/fem/run.md:12` - CalculiX: `ccx -i <job名>`（拡張子なし）。`OMP_NUM_THREADS`/`CCX_NPROC_EQUATIONS` で並列（要確認: 版・ビルド依存）。

## OpenFOAM（3 件）

- `types/cfd/input.md:24` - 雛形の `<...>` を埋める。OpenFOAM の functionObject 構文は版（ESI/Foundation）で異なる（要確認）。
- `types/cfd/scripts/cfd_check.py:3` 対応: OpenFOAM（log.*）, ANSYS Fluent（transcript の residual 表）, FLOW-3D（パターンは cfd_patterns.py。全て要確認）。
- `types/cfd/scripts/cfd_check.py:41` (r"FOAM FATAL ERROR", "software", "other", "OpenFOAM の致命エラー（原因は文面で要確認）"),

## Fluent（3 件）

- `types/cfd/check.md:14` - Fluent: `Error:`, `Divergence detected in AMG solver: <変数>`, `floating point exception`。終了マーカーは版・journal 依存のため V0 は「エラーなし＋要求反復/時刻到達」で判断（要確認）。
- `types/cfd/thresholds.json:16` "source": "Fluent の energy 既定の収束基準 1e-6（要確認）に準拠した経験則。熱流体は流れより厳しく取る"
- `types/cfd/scripts/cfd_check.py:48` (r"^\s*Error:", "software", "other", "Fluent の Error:（要確認）"),

## FLOW-3D（15 件）

- `types/ca/templates/exaca_input.jsonc:24` // --- 外部温度データ（FLOW-3D 等から変換）: ファイル名リスト・層ごとの読み込み方式（要確認）
- `types/cfd/analyze.md:5` - FLOW-3D: 結果ファイル（flsgrf 系の想定・要確認）は専用ポストプロセッサ/変換ツールで時系列 CSV・断面・体積積分に書き出す（TODO: 手順と書き出せる量）。書き出した CSV を `cfd_extract.py`（列確認）へ。
- `types/cfd/analyze.md:36` - **ExaCA 形式**: `--exaca-out` は 1 行 `x,y,z,tm,tl,cr`（融解時刻・液相線時刻・冷却速度）を追記する。**列の並び・単位・必須の形式は ExaCA の版で確認（要確認）**。大量の点は FLOW-3D 側のポスト処理で一括出力して同形式に変換する（スク
- `types/cfd/check.md:6` - `cfd_check.py` の FLOW-3D は `--code flow3d --log <メッセージファイル> [--pattern KEY=REGEX]`。パターンの既定は `cfd_patterns.py`（**全て要確認・未設定の項目は unknown**）。
- `types/cfd/check.md:13` - FLOW-3D: **要確認**。V0 は (1) 正常終了マーカー（`complete` パターン）、(2) 致命エラー（`fatal`）、(3) NaN/Inf（`nan`）。`complete` が未設定なら V0 は `unknown`（pass にしない）。TODO: 実ログで正常終了
- `types/cfd/check.md:26` - **FLOW-3D の時間刻み（V1。パターンは要確認）**: メッセージファイルの 1 ステップ行（`step_line`: 名前付きグループ cycle/time/dt）から dt の履歴を取り、`dt_last/dt_max < V1.dt_collapse_ratio` を numeri
- `types/cfd/overview.md:31` | 未自動化 | LES 解像度、領域感度の比較表、ベンチマーク比較（V6）、運動量収支、FLOW-3D の収支項目の抽出（要確認） |
- `types/cfd/thresholds.json:41` "source": "経験則・要調整（FLOW-3D の圧力反復非収束メッセージ行数/ステップ数。パターン要確認）"
- `types/cfd/scripts/cfd_check.py:54` (r".", "software", "other", "FLOW-3D 側の致命エラー（パターンは要確認。メッセージ全文で原因を再分類）"),
- `types/cfd/scripts/cfd_check.py:338` v0_unk.append(f"{name}: FLOW-3D の正常終了マーカー未設定（--pattern complete=... で指定。要確認）")
- `types/cfd/scripts/cfd_patterns.py:4` FLOW-3D: **全て要確認**（版・設定でファイル名・メッセージ文言が異なる）。実ファイルで確認して埋める。
- `types/cfd/scripts/cfd_patterns.py:22` "log_globs": ["hd3msg*"], # TODO 要確認
- `types/cfd/scripts/cfd_patterns.py:25` r"MPI_ABORT was invoked"], # 汎用。FLOW-3D 固有の文言は TODO 要確認
- `types/cfd/templates/flow3d/prepin_record.md:6` | 区分 | 項目 | 値 | prepin のキー名（要確認） | 単位 | [vary] |
- `lib/thermal/thermal-coupling.md:31` - 座標の原点・向き（x/y/z と走査方向・造形方向の対応）、長さ・時間の単位（FLOW-3D 出力と ExaCA 入力の単位、要確認）、時間原点（熱解析の t=0 と CA のレイヤー開始時刻）を `thermal_transfer.json: frame` に記録（`ca.thermal.fr

## MICRESS（24 件）

- `types/phasefield/analyze.md:11` - **MICRESS**: 表形式出力（相分率・温度・時刻）→ `pf_scheil.py --export-csv` で CSV 化。場の出力形式・ビューアは版で要確認（チェックリスト 8 節に記録）。再開した run は連結して時刻重複を除く（`simwb.py concat`）。
- `types/phasefield/check.md:50` - `--code auto` は run/job に `*.dri` があれば MICRESS。ログ文言は `pf_patterns.py` の既定を `--patterns JSON` で上書き（`finished`, `step`（名前付きグループ t, dt）, `cutback`, `ab
- `types/phasefield/check.md:61` - **MICRESS（文言はすべて要確認。下表の空欄を実ログで埋めて `--patterns` JSON にする）**:
- `types/phasefield/check.md:89` - 線形化状態図: 温度・組成が線形化範囲内（範囲外の警告ログ、または入力と run の温度範囲の比較）。TQ 連携: 呼び出し失敗・収束失敗のログ件数 0。いずれも文言は要確認（`rules` に追加）。
- `types/phasefield/check.md:141` - 表形式出力は `pf_scheil.py --export-csv` で CSV 化（列名・区切りは MICRESS の出力で要確認。`--T-col/--fs-col/--fl-col` は名前か 0 始まり番号）。
- `types/phasefield/check.md:181` | 外部温度場と熱力学データの不整合（液相線・固相線・潜熱） | 熱解析と線形化/TQ の物性差 | 物性を揃える（`input.md` 熱履歴節） | physical/nonphysical（要確認） | redesign |
- `types/phasefield/check.md:186` - MICRESS: ACCESS e.V. 提供のマニュアル・サポート資料（版ごとの .dri キーワード・出力・推奨界面幅は要確認）、Steinbach et al., Physica D 94, 135 (1996)（多相場）
- `types/phasefield/guardrails.json:65` "summary": "入力で使う全元素・全相が TDB（ELEMENT/PHASE 行）に存在（.dri のキーワードは要確認: --dri-patterns で差し替え）",
- `types/phasefield/input.md:38` **注意**: キーワード・節名・ファイル拡張子は版で異なり、ここでは確証のあるもののみ書く。**要確認**は実 .dri・マニュアルで埋める（`templates/type/micress/dri_checklist.md` の「.dri キーワード/節」欄）。
- `types/phasefield/overview.md:20` ## MICRESS の特徴（要確認項目は各 md 節）
- `types/phasefield/run.md:15` - 実行は driving file を渡すバッチ実行。**コマンド書式・オプションは版・インストールで要確認**（`<MICRESS 実行ファイル> <.dri>` 形式かどうか等）。`submit.sh` は core のテンプレートから生成（module/環境・ライセンス変数の設定、`cd $
- `types/phasefield/run.md:19` - **restart**: restart ファイルの出力設定・再開方法（.dri のどこで指定するか、ファイル名・拡張子）は要確認。長時間計算は walltime 内で保存し、extend は `runs[].restart_from` を記録。再開前後で相分率・温度・時刻が連続すること、再開時
- `types/phasefield/thresholds.json:24` "source": "経験則・要調整（10–90 幅内に 4–5 点以上。採用値は V2 の収束で決める）。MICRESS の「数値界面幅（格子点数）」の推奨値は版・マニュアルで要確認",
- `types/phasefield/thresholds.json:31` "note": "F の 1 ステップ増加量/|F0|。MICRESS は全自由エネルギー列の有無を要確認"
- `types/phasefield/thresholds.json:36` "source": "経験則・要調整（非線形許容 nl_rel_tol に依存。陽解法では丸め程度、MICRESS は成分保存の精度を要確認）",
- `types/phasefield/thresholds.json:69` "source": "経験則・要調整（熱解析格子/MICRESS 格子の比。比が大きいと温度勾配・冷却速度が補間でなまる。系・補間法で要確認）",
- `types/phasefield/scripts/pf_check.py:10` - ログ文言は pf_patterns.py の既定（コード別）+ --patterns JSON。MICRESS の既定は未検証（要確認）
- `types/phasefield/scripts/pf_check.py:63` out, notes, fails = [], [f"code={code}" + ("（MICRESS 既定パターンは未検証・要確認）" if code == "micress" and not override else "")], []
- `types/phasefield/scripts/pf_guard.py:8` .dri のキーワードは未確認（要確認）: --dri と --dri-patterns（pf_tdb.py）で差し替える。既定は metadata.yaml の components/phases を使う。
- `types/phasefield/scripts/pf_guard.py:105` ap.add_argument("--dri-patterns", help=".dri 抽出パターンの JSON（pf_tdb.py。キーワードは要確認）")
- `types/phasefield/scripts/pf_patterns.py:16` MICRESS の文言・既定は「要確認」: 実ログで確認して JSON で埋める（check.md の MICRESS 節の表）。
- `types/phasefield/scripts/pf_patterns.py:47` # 要確認: 以下の MICRESS 固有パターンは未検証の汎用推測。実ログで確認して --patterns で上書きする。
- `types/phasefield/scripts/pf_patterns.py:59` "detail": "熱力学 DB/TQ 呼び出し失敗（要確認: DB・元素・相・温度範囲の不整合は input、TQ 内部異常は software に付け替え）"},
- `types/phasefield/scripts/pf_tdb.py:4` .dri: **MICRESS のキーワードは未確認（要確認）**。パーサは差し替え可能で、既定は何も抽出しない。

## ExaCA（75 件）

- `types/ca/analyze.md:4` - 粒統計: `uv run python scripts/ca_grains.py grains.csv --layout grid2d|flat|points --cell-size <単位> --drop-border --check`。平均粒径（2D: 2√(A/π)、3D: (6V/π)^
- `types/ca/check.md:10` - 判定できないレベルは `unknown`。ExaCA の終了マーカー・出力ファイル名は未設定が既定（要確認）→ `ca_patterns.py` / `--patterns` で埋めると V0 が厳密になる。
- `types/ca/check.md:15` | 正常終了 | `Exit_status = 0`（PBS）、終了マーカー（設定時。文言は要確認） |
- `types/ca/check.md:17` | 入力不備 | ファイルが開けない・JSON パースエラー（文言は要確認）→ input |
- `types/ca/check.md:25` - **全セル凝固**: 終了時に未凝固セルが残らない（`V1.unsolidified_fraction_max`。未凝固 ID の値は要確認、`--unsolidified-id`）。
- `types/ca/check.md:58` - **解析モデル**: Hunt の CET（G·R·N0·ΔTn から G_c）を `ca_thermal.py rates` で計算し、CA の CET 位置（G, R の掃引）と比較。柱状先端過冷度 ΔTc=(aV)^(1/n) の a, n（KGT 等へのフィット）は合金ごとに文献で要確認
- `types/ca/check.md:60` - **ベンチマーク**: ExaCA 公式の例題・論文結果との比較（要確認）。
- `types/ca/check.md:64` - バックエンド（CPU/GPU）・MPI ランク数を変えると乱数列が変わり得る → 結果が V3 の SE 内（`V7.qoi_rel_diff_max`）で一致するか。ビット一致は要求しない（要確認）。
- `types/ca/check.md:84` ## 参考（文献・要確認含む）
- `types/ca/check.md:87` - ExaCA 公式リポジトリと論文（Rolchigo et al.）: 入力形式・出力は版ごとに要確認
- `types/ca/input.md:4` - ExaCA の入力は **JSON 入力ファイル 1 つ**＋材料ファイル（界面応答関数の係数）＋方位ファイル（結晶方位ベクトル）＋（外部温度データなら）温度ファイル。実行は `ExaCA input.json` の形（要確認）。
- `types/ca/input.md:5` - 雛形: `templates/exaca_input.jsonc`（基準 1 つ。問題タイプ別の節をコメントで切替。**キー名はすべて要確認**: 実版の `examples/` で照合し、コメント行（`//`）は投入前に除く）。温度データの記録: `templates/thermal_tran
- `types/ca/input.md:9` ## 問題タイプ（キー名・型コードは要確認）
- `types/ca/input.md:16` ## JSON の主要項目（グループ名・キー名は要確認）
- `types/ca/input.md:20` | 材料ファイル名 / 方位ファイル名 | 材料: V(ΔT) の係数 A,B,C,D（形・単位は要確認）、凝固温度範囲 |
- `types/ca/input.md:22` | 領域 | セルサイズ（単位要確認）、時間刻み（要確認: 未指定なら自動か）、nx/ny/nz |
- `types/ca/input.md:23` | 核生成 | 密度（体積密度。単位は 10^12 m⁻³ 等、要確認）、平均過冷度 [K]、標準偏差 [K] |
- `types/ca/input.md:24` | 基板 | 粒径（平均）、表面サイト率、粉末層の扱い（要確認）、ベースプレートの粒 ID |
- `types/ca/input.md:25` | 温度データ | 解析的: G・R。外部: ファイル名リスト、層ごとの読み込み方式（要確認） |
- `types/ca/input.md:30` - 時間刻み: `V1.cfl_max` 以下（最大 V(ΔT) × dt / Δx）。ExaCA が dt を自動設定するか入力するかは要確認。`uv run python scripts/ca_thermal.py cfl --coef A B C D --dT <最大過冷度> --cell-s
- `types/ca/input.md:37` - 基板: 粒径分布・方位（ランダム/集合組織）。方位ファイルの形式（行ごとの方向余弦など）は要確認。方位数が少ないと集合組織指標が離散化の影響を受ける。
- `types/ca/input.md:39` ## 温度データ形式（要確認）
- `types/ca/input.md:46` | キー名・型 | 実版の `examples/` と照合。未知キーの警告/エラーの出方（要確認） |
- `types/ca/overview.md:16` | P5 run | ビルド（Kokkos バックエンド）、MPI/GPU、restart は標準では無い前提（要確認）→ walltime 見積り |
- `types/ca/overview.md:24` - **ExaCA の JSON キー名・ファイル名・ログ文言・単位は版で変わる。確信のないものは「要確認」と書き、公式リポジトリ（ORNL/LLNL の ExaCA、`examples/` と入力ドキュメント）で埋める。**
- `types/ca/plan.md:10` problem_type: directional # directional | single_melt_pool | from_file | other（ExaCA の型コードとの対応は要確認）
- `types/ca/plan.md:14` file_format: "" # tm/tl/cr 形式など（要確認）
- `types/ca/plan.md:21` interface_response: {} # V(ΔT) の係数（形は要確認）と出典・適用温度範囲
- `types/ca/plan.md:23` nucleation: {density: null, mean_undercooling: null, stdev_undercooling: null} # 単位は要確認
- `types/ca/plan.md:25` cell_size: null # 単位は要確認（µm 想定）
- `types/ca/run.md:4` - ExaCA は Kokkos ベース（CMake。ビルドオプション名・Kokkos 版・必要ライブラリ（MPI・JSON ライブラリ）は版で異なる、要確認）。バックエンド: Serial / OpenMP（CPU）/ CUDA・HIP・SYCL（GPU）。ビルド時に決まるため `system.b
- `types/ca/run.md:7` ## 実行コマンド例（要確認）
- `types/ca/run.md:9` mpirun -np <N> ExaCA input.json > log.exaca 2>&1 # CPU/MPI。GPU は 1 rank あたり 1 GPU が基本（要確認）
- `types/ca/run.md:13` - 資源: メモリは「セル数 × セルあたり変数」に比例（GPU はデバイスメモリが律速。`std::bad_alloc`/Kokkos の確保エラーは resource/memory か software、要確認）。小領域・短時間の試験で `resources_used` を実測してから本番。GP
- `types/ca/run.md:15` ## 出力（名前・形式は要確認）
- `types/ca/run.md:16` - 粒 ID（セルごと）、層 ID、結晶方位・粒の統計、実行条件のサマリ（JSON 等）、可視化用 VTK。後処理: ExaCA 付属の解析ツール（粒統計・極点図・IPF 用出力。名称・入力は要確認）または `scripts/ca_grains.py`、外部の EBSD 解析ソフト。
- `types/ca/run.md:20` - ExaCA に実行途中からの restart があるかは要確認。**標準では再開不可として運用**: walltime 超過は途中結果が使えないので `fix-resources`（walltime を増やして新 run）。`ca_check.py` は timeout を既定 `fix-res
- `types/ca/run.md:25` - ログ末尾の進行表示（層・時刻・凝固率のような行があるか、要確認）、`qstat` の `resources_used`。
- `types/ca/thresholds.json:15` "source": "V·dt/Δx の上限。経験則・要調整（ExaCA の推奨は要確認）"
- `types/ca/scripts/ca_check.py:7` V0: PBS 層（classify_pbs）→ ログのルール（ca_patterns.py。ExaCA の文言は要確認）→ 終了マーカー（設定時）→ 出力ファイル
- `types/ca/scripts/ca_check.py:9` どちらの入力も無ければ unknown。ExaCA は標準で restart しない前提（要確認）→ timeout は既定 fix-resources
- `types/ca/scripts/ca_check.py:72` pbs.detail += "。ExaCA は標準で restart しない前提のため walltime を増やして再実行（要確認）"
- `types/ca/scripts/ca_check.py:114` f"出力検査={'実施' if pat['outputs'] else '未設定（要確認）'}"))
- `types/ca/scripts/ca_check.py:116` verdicts.append(sc.Verdict("V0", "unknown", "Exit_status 不明で終了マーカー未設定（ca_patterns.py/--patterns を要確認）"))
- `types/ca/scripts/ca_check.py:144` f1 = f1 or sc.Failure("input", "parameter", "未凝固セルが残る（温度データが領域を覆わない/終了時刻不足。要確認）",
- `types/ca/scripts/ca_grains.py:8` 粒 ID の出力形式（ExaCA の VTK/CSV の列・順序）は要確認。ここでは単純なテキスト配列のみ読む（変換は利用者側）。
- `types/ca/scripts/ca_grains.py:56` p.add_argument("--exclude", nargs="*", type=int, default=[0], help="粒として数えない ID（既定 0。未凝固/基板は要確認）")
- `types/ca/scripts/ca_guard.py:63` return out(0 if fr <= lim else 1, f"{a.dir}: Hunt と正反対の判定 {bad}/{len(pts)}（{th.fmt('V6.cet_mismatch_frac_max')}）。係数・ΔTc は文献で要確認")
- `types/ca/scripts/ca_patterns.py:3` ExaCA の実ログ文言・出力ファイル名は確認できていない（要確認）。確認後は `ca_check.py --patterns FILE.json`
- `types/ca/scripts/ca_patterns.py:9` outputs : 完全性を見る出力ファイルの glob のリスト（run_dir 相対。空 = 検査しない）。要確認
- `types/ca/scripts/ca_patterns.py:10` log_globs: ログ候補（--log 未指定時に順に探す）。要確認
- `types/ca/scripts/ca_patterns.py:27` "category": "software", "subcategory": "other", "detail": "Kokkos/C++ 例外（GPU メモリ不足の可能性。要確認）",
- `types/ca/scripts/ca_patterns.py:30` "subcategory": "missing_file", "detail": "入力・材料・方位・温度ファイルが開けない（要確認）", "severity": "fail"},
- `types/ca/scripts/ca_patterns.py:32` "detail": "nan/inf（要確認: 出力の列名等の誤検出もあり得る）", "severity": "warn"},
- `types/ca/scripts/ca_thermal.py:2` """ExaCA 向け温度データの準備・範囲チェック（形式は要確認: 列名・単位・ファイル構成は引数で指定）。
- `types/ca/scripts/ca_thermal.py:7` 点ごとの温度履歴 → 融解時刻 tm・液相線通過時刻 tl・冷却速度 cr（列順 x,y,z,tm,tl,cr。ExaCA の要求列は要確認）
- `types/ca/scripts/ca_thermal.py:11` cfl (--vmax V | --coef A B C D --dT K) --cell-size dx --dt dt V·dt/dx（V(ΔT)=AΔT³+BΔT²+CΔT+D、係数形は要確認）
- `types/ca/scripts/ca_thermal.py:98` print("# 係数・φ 依存・ΔTc の式は文献で要確認（check.md V6）")
- `types/ca/templates/exaca_input.jsonc:1` // ExaCA 入力 JSON の基準雛形（1 つ）。グループ名・キー名・単位・型コードは全て「要確認」。
- `types/ca/templates/exaca_input.jsonc:5` // 問題タイプ（要確認）: 一方向凝固 / 単一溶融池 / 外部温度ファイル。型コードは版で確認
- `types/ca/templates/exaca_input.jsonc:7` "MaterialFileName": "material.json", // 界面応答関数の係数。要確認
- `types/ca/templates/exaca_input.jsonc:8` "GrainOrientationFile": "orientations.csv", // 方位ベクトル。要確認
- `types/ca/templates/exaca_input.jsonc:11` "CellSize": 2.5, // 単位は要確認（µm 想定）
- `types/ca/templates/exaca_input.jsonc:12` "TimeStep": 1.0e-7, // 単位は要確認。V·dt/Δx <= V1.cfl_max。未指定で自動の可能性（要確認）
- `types/ca/templates/exaca_input.jsonc:16` "Density": 1.0, // 体積密度。単位（10^12 m^-3 など）は要確認
- `types/ca/templates/exaca_input.jsonc:21` // --- 一方向凝固（解析的）: G [K/m]、R は速度か冷却速度か要確認
- `types/ca/templates/exaca_input.jsonc:28` "MeanSize": 10.0, // 基板の平均粒径。単位・キー名は要確認
- `types/ca/templates/exaca_input.jsonc:29` "FillBottomSurface": false // 要確認
- `types/ca/templates/exaca_input.jsonc:34` "PrintBinary": false // 要確認
- `types/ca/templates/exaca_input.jsonc:35` // 出力する場（粒 ID・層 ID・方位など）の指定キーは要確認
- `types/ca/templates/temperature_checklist.md:1` # 温度データ準備チェックリスト（外部熱解析 → ExaCA。形式は要確認）
- `types/ca/templates/temperature_checklist.md:10` - [ ] 座標の原点・向き（走査方向・造形方向との対応）・長さ/時間単位・時間原点を `frame` に記入。ExaCA 側の単位と一致（要確認）
- `types/cfd/scripts/cfd_thermal.py:8` [--xyz X Y Z --exaca-out f.csv] # ExaCA 入力形式の 1 行を追記（列・単位は要確認: x,y,z,tm,tl,cr）
- `lib/thermal/thermal-coupling.md:17` - 多パス・多層では同一点が複数回溶融する。`ca_thermal.py convert` は点ごとの溶融-凝固サイクル数を報告（`--cycle first|last`）。採用サイクル、前の組織を基板として引き継ぐか（エピタキシャル成長）を `thermal_transfer.json: reme
- `lib/thermal/thermal-coupling.md:23` - 単位: ExaCA 入力の R が「速度」か「冷却速度」か版で確認（要確認）。取り違えると G·R が桁でずれる。`ca_thermal.py rates` で G, R, G·R, G/R, Hunt CET 判定。

## DFT 一般（24 件）

- `types/dft/check.md:35` - **SCF 速度の目安（`V1.scf_max_iter_ratio`）**: 最大 SCF 反復数/NELM が閾値以上なら evidence に要確認を付ける（verdict は変えない）。通常は 10–30 反復。
- `types/dft/check.md:40` | `PBS: job killed: mem`、OOM、素の `Killed`（要確認） | メモリ不足 | 並列数・NCORE/KPAR・rank 数を調整、資源増 | resource/memory（自動） | fix-resources |
- `types/dft/check.md:44` | `forrtl:`、`Segmentation fault` | 異常終了（原因不明, 要確認） | ログ・ライブラリ・並列設定を確認 | software/crash（自動） | report |
- `types/dft/check.md:47` | `VERY BAD NEWS`/`internal error in subroutine`（`POSMAP` 等, 要確認） | 構造・対称性・入力値の不整合 | SYMPREC↑ か ISYM=0、構造の対称性を整える | input/parameter（自動） | fix-input |
- `types/dft/check.md:53` | `BRMIX: very serious problems`（要確認） | 電荷密度の混合破綻（初期構造不良・格子の対称性） | 構造・POSCAR 再点検、ISYM=0、ICHARG/ISTART 見直し | numerical/divergence（自動） | fix-input |
- `types/dft/elements.json:2` "_comment": "元素集合の定義（dft_guard.py が読む）。出典の無いものは「経験則・要確認」。集合の増減は guardrails の判定に直結するので変更時は判断ログに理由を残す。",
- `types/dft/elements.json:11` "source": "経験則・要確認（磁性を持つ 3d 元素）",
- `types/dft/elements.json:46` "source": "3d/4d/5d 遷移金属は Materials Project の +U 対象（Jain et al., PRB 84, 045115 (2011)）。f 元素は +U か f-in-core PP の選択が必要（経験則・要確認）",
- `types/dft/elements.json:47` "note": "anions（O, F）と共存する場合に U の有無と出典の記録を要求。系ごとの要否は要確認"
- `types/dft/elements.json:83` "source": "経験則・要確認（原子番号 72 以上が目安。SOC の要否は QoI 依存）",
- `types/dft/plan.md:48` | 生成汎関数 | 計算汎関数と PP の生成汎関数を一致させる（PBE 計算に LDA 生成 PP を使わない）。PBEsol・SCAN・HSE の PP の扱いは版依存（要確認: 使用コードの推奨 PP） |
- `types/dft/plan.md:49` | 半内殻（_pv/_sv/_d） | アルカリ・アルカリ土類・前期遷移金属・13–14 族 d 電子（Ga/In/Ge の _d 等）は半内殻入りを基本に検討。高圧・短い結合長・電荷移動が大きい系・磁性や +U を扱う遷移金属は特に。選択はコード公式の推奨 PP 一覧に従い（要確認: 版で異なる）
- `types/dft/plan.md:53` | ゴースト状態 | 単体のバンド構造/DOS に不自然な低エネルギー状態がないか、別の PP との比較で確認（要確認: 判定基準はコード・PP 依存） |
- `types/dft/plan.md:60` | 遷移金属酸化物・f 電子系 | +U を使うか、使うなら U 値と出典（`system.hubbard_u`）。U を入れる化合物と入れない化合物（金属単体など）のエネルギーを混ぜると不整合（Materials Project の GGA/GGA+U 混合補正: Jain et al., PRB
- `types/dft/plan.md:66` | 分子参照（O2, N2, H2 など） | GGA での既知誤差（O2 の結合エネルギー過大など）。補正を使うなら出典と補正量を記録（Wang et al., PRB 73, 195107 (2006); Jain 2011。値は要確認）。ボックスサイズ・スピン（O2 は三重項）も確認 |
- `types/dft/plan.md:70` 上の注意事項のうち機械判定できるものは script ルール、できないものは manual（人が ack を記録）。error はゲートを止め（waiver で理由付き解除のみ）、warn は記録して続行。元素集合は `elements.json`（出典・要確認注記付き）、閾値は `threshol
- `types/dft/scripts/dft_check.py:78` fail = sc.Failure("unknown", "", "終了マーカーが無いが原因のログ文字列なし（要確認: walltime・手動停止・ファイルシステム）",
- `types/dft/scripts/dft_check.py:84` fail = sc.Failure("unknown", "", "vasprun.xml が途中で切れている（要確認）", "vasprun.xml に </modeling> なし", "report")
- `types/dft/scripts/dft_check.py:104` ev.append("SCF 反復が NELM 近傍（%d/%d, %s）。混合設定を要確認" % (max(it), nelm, th.fmt("V1.scf_max_iter_ratio")))
- `types/dft/scripts/dft_check.py:117` ev.append("磁気モーメント消失の疑い（要確認, %s）" % th.fmt("V1.mag_lost_initial_abs", "V1.mag_lost_final_abs"))
- `types/dft/scripts/dft_check.py:143` fail = sc.Failure("unknown", "", "JOB DONE が無いが原因のログ文字列なし（要確認: walltime・手動停止）",
- `types/dft/scripts/dft_common.py:297` return sc.Failure(cat, sub, desc + ("" if sure else "（要確認）"),
- `types/dft/scripts/dft_common.py:337` fail = sc.Failure("scheduler", "launch", "%s が無い。計算コードが起動していない（要確認）" % what, "run_dir に %s なし" % what, "rerun")
- `types/dft/scripts/dft_guard.py:140` return say(enc >= mn, "%s を含む。ENCUT=%g eV（下限の目安 %g eV。elements.json hard。要確認）" % ("/".join(hard), enc, mn))

## MD 一般（13 件）

- `types/md/check.md:122` | pbs.log にメモリ超過・`Cgroup mem limit exceeded` | mem 指定不足・系が大きい | resource / memory | fix-resources | mem を増やす（`Killed` のみは要確認） |
- `types/md/check.md:144` | seed 間で大きく異なる | 準安定状態のトラップ | physical / nonphysical（要確認） | redesign | 試行数増、増強サンプリング、初期構造の多様化 |
- `types/md/plan.md:44` | ReaxFF | パラメータセットが対象元素を含むこと。セットの想定系（水系・燃焼・酸化物など）と目的の系が合うかは出典で確認 | 元素の包含は同上。適用性は要確認（出典） |
- `types/md/plan.md:47` | H を含む | 拘束なし 0.5–1 fs、H 結合拘束で 2 fs。水素質量再配分でさらに大きい Δt は可能な場合があるが要確認 | `md.constraint.hydrogen_dt` |
- `types/md/plan.md:50` | 軽元素（H・Li など）の低温物性 | 核の量子効果が無視できない場合がある（古典 MD の適用範囲を確認。要確認） | design で明記 |
- `types/md/scripts/md_check.py:105` res.cand("unknown", "", "終了マーカーなし。異常終了か打切り（要確認: pbs.log・ログ末尾）", 0, "`Total wall time` なし", "report")
- `types/md/scripts/md_check.py:122` res.cand("unknown", "", "最終 Step が目標未達。timer timeout・walltime 打切りなら extend（要確認: pbs.log と照合）",
- `types/md/scripts/md_check.py:133` res.fail1(f"最小化停止理由 '{crit}'（要確認: 収束とみなせない）")
- `types/md/scripts/md_check.py:166` res.cand("unknown", "", "終了マーカーなし。異常終了か打切り（要確認: pbs.log・ログ末尾）", 0, "`Finished mdrun` なし", "report")
- `types/md/scripts/md_check.py:192` res.fail1("EM: machine precision で停止、要求 Fmax 未達（要確認）")
- `types/md/scripts/md_check.py:194` res.cand("numerical", "nonconvergence", "EM が machine precision で停止（要求 Fmax 未達。要確認）", ln, line)
- `types/md/templates/gromacs/md.mdp:7` ; nve 250000 yes no no no（nstcalcenergy=10, nstenergy=100。verlet-buffer-tolerance=-1 で rlist/nstlist を明示するかは要確認: 版による）
- `types/md/templates/lammps/in.run.lmp:33` # econserve = etotal + 熱浴/圧力浴の累積エネルギー（保存量）。使用版で未対応なら削除（要確認）

## DEM 一般（21 件）

- `types/dem/check.md:17` - 実行中の比: `fix check/timestep/gran` を thermo に出す（`templates/type/in.packing.liggghts`）。`dem_check.py` が最大値を閾値（既定 0.3、`--max-rayleigh/--max-hertz`）と比較。列
- `types/dem/check.md:25` - 剛性（E）スケーリング: E を 2 水準以上で QoI が不変。密充填の応力–ひずみ初期勾配は E 依存なので、準静的 QoI（強度・摩擦角・充填率）で評価。剛性数 κ = (E*/p)^(2/3)（`dem_numbers.py stiffness`）を併記し、剛体極限に十分近いか（閾値は文
- `types/dem/check.md:60` - 同一設定・同一並列数の再実行（バイナリ一致を期待できるかは実装依存・要確認）。
- `types/dem/input.md:13` | 基本 | `units si` / `atom_style sphere` / `atom_modify map array` / `newton off`（examples/pour 準拠。on でも動くかはバージョン依存・要確認）/ `comm_modify vel yes`（接触計算にゴー
- `types/dem/input.md:15` | normal | `hooke k damp` / `hertz kn damp` / `hertz/material E damp nu`（E, nu から Hertz 係数）。`damp` は法線減衰係数で、反発係数 e との対応は damping・モデル依存 → 単粒子落下で e を校正（
- `types/dem/input.md:16` | tangential | `tangential mindlin k_t x_gamma mu_t`（`k_t=NULL` で E, nu から算出。`hertz/material` と併用）/ `linear_history k_t x_gamma mu_t` / `linear_nohist
- `types/dem/input.md:17` | rolling / twisting | `rolling sds k_roll gamma_roll mu_roll`、`twisting marshall`（引数なし）/ `twisting sds k gamma mu`。引数順は要確認 |
- `types/dem/input.md:19` | 旧スタイル | `pair_style gran/hooke/history` / `gran/hertz/history Kn Kt gamma_n gamma_t xmu dampflag [limit_damping]`（Kt=NULL で Kn の 2/7 倍）。新規は `granula
- `types/dem/input.md:23` | 壁（region） | `fix w all wall/gran granular <係数列> region <regionID>`（`region` の `side in/out`、`move`/`rotate` で動く壁。移動量は箱の基準位置からの変位の equal 変数 `v_x`。`vd
- `types/dem/input.md:26` | 粒子生成（連続投入） | `fix dep all deposit N type M seed region <ID> near <R> attempt <n> vz ...`。球の径・密度の指定は pour か `set` を使う（deposit 単独での指定は要確認） |
- `types/dem/input.md:29` | エネルギー | `compute kt all ke`（並進）/ `compute rke all erotate/sphere`（回転）。thermo の `ke` は温度の自由度に依存するため `compute ke` を推奨。粒子数が変わる系は `compute_modify thermo
- `types/dem/input.md:47` | 接触ダンプ | `compute pair/gran/local` | `compute pair/local`（要確認） |
- `types/dem/input.md:48` | restart | `read_restart` 後に材料・壁・fix を再定義 | `read_restart` 後に `pair_style`/`pair_coeff`・壁・fix を再定義（pair の係数が restart に残るか・接触履歴は要確認） |
- `types/dem/scripts/dem_check.py:80` failure = sc.Failure("unknown", detail="終了マーカー/thermo が無いが原因ログなし。walltime 切れ・kill の可能性（要確認: pbs.log, qstat -x）",
- `types/dem/scripts/dem_check.py:130` failure = sc.Failure("numerical", "instability", f"Dangerous builds={v:g}: 近接リスト更新漏れ（要確認: neigh_modify の delay/every/check・skin、Δt）",
- `types/dem/scripts/dem_check.py:141` failure = sc.Failure("physical", "nonphysical", f"KE 比 {r:.3g} が閾値超過: 未平衡（安定化を延長して再確認。要確認）",
- `types/dem/scripts/dem_guard.py:84` msgs.append(f"{os.path.basename(f)}: create_box の type 数が変数（要確認）")
- `types/dem/scripts/dem_numbers.py:4` stiffness 剛性数 κ = (E*/p)^(2/3)（Hertz）、E* = E/(2(1-nu^2))（同材料）。要確認: 剛体極限の閾値は文献依存
- `types/dem/scripts/dem_triaxial.py:12` 注意: ダイレイタンシー角 ψ の換算は定義依存（要確認）。ここでは dε_v/dε_a のみ出す。
- `types/dem/templates/in.dem.liggghts:85` variable fz equal f_lid[3] # lid が受ける z 方向力（成分の並び要確認）
- `types/dem/templates/triaxial_yade.py:47` s, e = triax.stress, triax.strain # 応力は引張正の定義（符号は要確認）→ 圧縮正に直す

## FEM 一般（14 件）

- `types/fem/check.md:44` | zero pivot / numerical singularity | 拘束不足・未接続部品・材料 0 剛性（座屈・材料不安定なら numerical。要確認） | 剛体モード拘束、接続確認 | input / parameter | fix-input | ○ |
- `types/fem/scripts/fem_check.py:44` 列配置は版により異なり得る（要確認）ため、小数表記の連続 3 値を (total, step, inc) 時間とみなす。"""
- `types/fem/scripts/fem_check.py:156` "特異（剛体モード・未接続・剛性 0 の疑い）（要確認: 座屈・材料不安定・接触なら numerical）", ev)
- `types/fem/scripts/fem_check.py:165` return sc.Failure("input", "missing_file", "入力ファイルが開けない（要確認: メッセージ書式は版依存）", ev)
- `types/fem/scripts/fem_check.py:167` return sc.Failure("unknown", "", "***ERROR あり。内容から入力不正か数値問題かを判断（要確認）", ev or "ログに完了マーカーなし")
- `types/fem/scripts/fem_check.py:187` "unknown", "", "'*** ERROR' または Traceback あり（要確認）", hit([p], r"\*\*\* ERROR|Traceback")))}
- `types/fem/scripts/fem_check.py:192` "unknown", "", f"終了マーカー '{marker}' なし（要確認）", f"{os.path.basename(logs[0])}: マーカーなし")}
- `types/fem/scripts/fem_check.py:240` return sc.Failure("input", "parameter", "'*** ERROR ***'（要確認: 入力の誤りか実行時エラーかはメッセージで判断）",
- `types/fem/scripts/fem_check.py:242` return sc.Failure("unknown", "", "終了マーカーなし。打切り原因を特定できない（要確認）", f"{os.path.basename(path)}: 'Finished Executing' なし")
- `types/fem/scripts/fem_check.py:264` return sc.Failure("input", "parameter", "*ERROR（要確認: 入力の誤りか数値問題かはメッセージで判断）", ev)
- `types/fem/scripts/fem_check.py:265` return sc.Failure("unknown", "", "'Job finished' なし。打切り原因を特定できない（要確認）", f"{os.path.basename(path)}: 'Job finished' なし")
- `types/fem/scripts/fem_check.py:308` failure = sc.Failure("unknown", "", f"Exit_status={es} だがログは正常終了（要確認: ラッパ・後処理）" if es not in (None, 0)
- `types/fem/scripts/fem_check.py:309` else "fail の原因を分類できない（要確認）", e0)
- `types/fem/scripts/fem_guard.py:85` "曲げ・非圧縮でロッキングの恐れ（2 次/低減/ハイブリッドを検討。要確認）")

## CFD 一般（18 件）

- `types/cfd/check.md:42` - **LES の解像度**: 解像乱流エネルギー比 > 80%（Pope）、壁面解像 LES は Δx+≈50–100, Δz+≈15–40, y+<1（文献により幅がある目安。要確認）、SGS 粘性比 ν_sgs/ν。LES の「格子収束」は SGS モデルと格子が一体なので RANS の GC
- `types/cfd/check.md:102` - 移流 `Co = UΔt/Δx`、熱源通過時間 `D_beam/V_scan` に対して Δt が十分小さい（目安: 通過時間の数十分の 1 以下。経験則・要確認）。
- `types/cfd/run.md:16` | 段 | 内容 | 要確認（TODO） |
- `types/cfd/scripts/cfd_check.py:40` (r"FOAM FATAL IO ERROR", "input", "syntax", "辞書の入出力エラー（キー欠落・構文。要確認）"),
- `types/cfd/scripts/cfd_check.py:45` (r"(?i:floating point exception)", "numerical", "divergence", "FPE（発散の疑い。要確認）"),
- `types/cfd/scripts/cfd_check.py:46` (r"(?i:licen[cs]e)", "resource", "license", "ライセンスエラー（要確認）"),
- `types/cfd/scripts/cfd_check.py:47` (r"(?i:cannot (open|read)|no such file|not found)", "input", "missing_file", "ファイルが開けない（要確認）"),
- `types/cfd/scripts/cfd_check.py:53` (r"(?i)floating point exception", "numerical", "divergence", "FPE（要確認）"),
- `types/cfd/scripts/cfd_check.py:216` ev.append("非定常: 時間ステップ内反復の低下は固定の閾値で判定しない。各ステップ末の残差を目視で確認（要確認）")
- `types/cfd/scripts/cfd_check.py:272` ev.append("閾値: " + th.fmt("V1.dt_collapse_ratio", "V1.pressure_nonconv_frac") + "（パターンは要確認）")
- `types/cfd/scripts/cfd_check.py:343` v0_fails.append(sc.Failure("unknown", "", "終了マーカーなし（途中終了/walltime 切れの疑い。要確認）", f"{name}: 末尾に終了マーカーなし"))
- `types/cfd/scripts/cfd_check.py:359` v0_fails.append(sc.Failure("unknown", "", "終了マーカー 'End' なし（途中終了。要確認）", f"{name}: 'End' なし"))
- `types/cfd/scripts/cfd_patterns.py:9` log_globs run_dir 内の既定ログ名（glob）。要確認（TODO: 実際のメッセージ/サマリーファイル名）
- `types/cfd/scripts/cfd_patterns.py:23` "complete": [], # TODO 要確認: 正常終了時に出る行
- `types/cfd/scripts/cfd_patterns.py:27` "step_line": "", # TODO 要確認
- `types/cfd/scripts/cfd_patterns.py:28` "pressure_nonconv": [], # TODO 要確認
- `types/cfd/scripts/cfd_patterns.py:29` "dt_limit": {}, # TODO 要確認
- `types/cfd/scripts/cfd_steady.py:54` f"{a.col} が末尾窓で定常でない（振動・ドリフト。物理的非定常の可能性もあり要確認）", ev)

## Phase Field 一般（33 件）

- `types/phasefield/check.md:63` | 確認 | ログの文言（要確認） | 失敗時の分類 |
- `types/phasefield/check.md:116` - スピノーダル・粗大化: 領域が最速波長 λ_max（`pf_params.py --c0`）に対し十分大きく（目安 ≥ 10 λ_max、経験則・要確認）、粗大化の終盤は粒径 ≪ 領域（有限サイズで指数が見かけ上低下）。
- `types/phasefield/check.md:139` - 判定: 既定は帯判定（`V5.scheil_band_tol`）。固相拡散が無視できる条件（Scheil 的）は `--ref scheil` と `V5.scheil_rmse_max`。fail → physical/nonphysical（要確認: 線形化範囲・k・ml・c0・拡散係数・冷
- `types/phasefield/check.md:150` - **ベンチマーク**: PFHub（NIST）。手順雛形は `templates/type/pfhub_benchmark.md`。番号と内容（1: スピノーダル分解、2: Ostwald 熟成、3: デンドライト凝固、4: 弾性連成析出、7: MMS、8: 核生成）は PFHub 公式ページで
- `types/phasefield/check.md:166` | 自由エネルギーが増加（`V5.energy_increase_rel`） | Δt 過大・不安定スキーム・AMR 投影・ノイズ | Δt↓、安定化スキーム、ノイズ有無の確認 | numerical/instability（要確認） | fix-input |
- `types/phasefield/elements.json:5` "source": "一般的知見: 侵入型溶質の拡散係数は置換型より数桁大きい（例: Fe 中の C, N, H）。陽解法の Δt 上限は最大拡散係数で決まる（Δt <= Δx²/(2dD_max)）ため、これらを含むと Δt 制約が厳しくなり、準平衡（瞬時平衡）扱いにするかの判断が要る。B は母相
- `types/phasefield/guardrails.json:387` "summary": "相分率の和 = 1（多相場の Σφ_i = 1）。列名は要確認（表形式出力の実列名に置換）",
- `types/phasefield/guardrails.json:392` "<相分率列 1（要確認）>",
- `types/phasefield/guardrails.json:393` "<相分率列 2（要確認）>"
- `types/phasefield/guardrails.json:404` "summary": "組織スケール（アーム間隔等）の桁が妥当（単位の取り違え・領域/時間スケールの誤りの検知）。列名は要確認",
- `types/phasefield/input.md:44` ### 主要セクション（概念。キーワード・順序は要確認）
- `types/phasefield/input.md:56` - **数値界面幅は格子点数で指定**する（物理幅ではない）。物理界面エネルギー・モビリティとの関係は版・設定（薄界面補正の有無）で変わるため、採用値と根拠を記録し V2 で収束を確認する。点数の推奨値はマニュアルで確認（要確認。`V2.interface_cells_min` は経験則）。
- `types/phasefield/run.md:17` - **ncpus**: 並列化の方式・スレッド数指定は版で要確認。小さい試験で `resources_used`（walltime, mem）を実測してから本番。3D はメモリ（格子点数 × 相数 × 成分数）を見積もる。
- `types/phasefield/run.md:18` - **時間刻み**: 自動制御が基本。履歴（刻みの推移・縮小回数）はログに出る設定にする（出力文言は要確認）。刻みが極小に張り付く run は止めて fix（Δx・界面幅・核生成・温度場の入力を疑う）。
- `types/phasefield/run.md:20` - 出力（結果ファイル群・ログ・表形式出力）の名前・拡張子は版で異なる（要確認。チェックリスト 8 節に実名を記録）。表形式出力は `pf_scheil.py --export-csv` で CSV 化して V5 に使う。
- `types/phasefield/scripts/pf_check.py:92` notes.append(f"V0 要確認（warn 規則）: {rule['detail']} — {msg}")
- `types/phasefield/scripts/pf_check.py:109` f0.append(sc.Failure("unknown", "", "終了マーカー・到達時刻が不足。ログから原因を特定できない（要確認）", f"{log}: " + "; ".join(probs)))
- `types/phasefield/scripts/pf_common.py:122` "numerical", "instability", "F が増加（要確認: Δt 過大・離散化・AMR 投影・ノイズ/外部仕事の有無）", f"{col}: 最初の増加は {inc[0][1] + 1} 点目"))
- `types/phasefield/scripts/pf_guard.py:218` return say(UNK, f"anisotropy_symmetry={n!r}: 2D の n 回対称（整数）のみ判定。3D 立方等は要確認で手動")
- `types/phasefield/scripts/pf_patterns.py:48` "finished": [], # 要確認: 正常終了を示す行（実ログから）
- `types/phasefield/scripts/pf_patterns.py:49` "step": None, # 要確認: 時刻と時間刻みが出るログ行（名前付きグループ t, dt）
- `types/phasefield/scripts/pf_patterns.py:51` "cutback": [], # 要確認: 時間刻み縮小・やり直しの行
- `types/phasefield/scripts/pf_patterns.py:61` "subcategory": "license", "severity": "warn", "detail": "ライセンス取得失敗の疑い（要確認）"},
- `types/phasefield/scripts/pf_patterns.py:64` "detail": "線形化範囲外の疑い（要確認: 温度・組成が線形化状態図の範囲外）"},
- `types/phasefield/scripts/pf_patterns.py:66` "detail": "error/fatal を含む行（要確認: 内容で分類）"},
- `types/phasefield/scripts/pf_scheil.py:135` "固相率が Scheil/てこの帯と不一致（要確認: 線形化範囲・k・ml・c0 の入力、拡散係数、冷却速度、核生成・領域サイズ）", ev)
- `types/phasefield/templates/moose_allen_cahn.i:36` int_width = 2.2 # 定義（tanh の係数との関係）は要確認 -> 初期後に pf_fit.py profile で実測幅を確認
- `types/phasefield/templates/moose_allen_cahn.i:83` type = TotalFreeEnergy # f_loc + κ/2|∇η|²（要確認: 版により引数名が異なる）
- `types/phasefield/templates/moose_cahn_hilliard.i:33` seed = 1 # job.yaml の seed と一致させる。並列数で乱数列が変わりうる（V7 要確認）
- `types/phasefield/templates/moose_cahn_hilliard.i:89` type = TotalFreeEnergy # f_loc + κ/2|∇c|²（要確認: 版により引数名が異なる）
- `types/phasefield/templates/pfhub_benchmark.md:19` ## 要確認
- `types/phasefield/templates/micress/dri_checklist.md:17` | 数値界面幅（格子点数） | | | 4 点前後が目安の記述あり（要確認）。V2 で収束を確認 | `params.interface_width_cells` |
- `types/phasefield/templates/micress/dri_checklist.md:50` | 異方性（種類・強度・軸） | | | 形式は版で異なる（要確認） | `params.anisotropy_strength` |

## 一般の閾値・共通（25 件）

- `types/dft/thresholds.json:31` "note": "最終値の絶対値がこれ未満なら磁気モーメント消失の疑い（evidence に要確認。verdict は変えない）"
- `types/dft/thresholds.json:90` "source": "経験則・要確認（桁の妥当性。高圧水素等は下回り得る）"
- `types/dft/thresholds.json:95` "source": "経験則・要確認（桁の妥当性。真空を含むスラブ・分子は対象外）"
- `types/dft/thresholds.json:100` "source": "経験則・要確認（桁の妥当性。典型的な化合物の形成エネルギーは数 eV/atom 以内）"
- `types/dft/thresholds.json:105` "source": "経験則・要確認（準安定相でも通常 1 eV/atom 程度まで）"
- `types/dft/thresholds.json:110` "source": "経験則・要確認（桁の妥当性）"
- `types/dft/thresholds.json:115` "source": "経験則・要確認（桁の妥当性。スーパーセルは対象外）"
- `types/dft/thresholds.json:150` "source": "経験則・要確認（固体の B0' の典型範囲）"
- `types/dft/thresholds.json:155` "source": "経験則・要確認"
- `types/phasefield/thresholds.json:59` "source": "経験則・要確認（スピノーダルで領域 ≥ 10 λ_max）。人が判定する際の参照値（現状スクリプト未使用）"
- `types/phasefield/thresholds.json:64` "source": "経験則・要確認（デンドライト列の領域幅/一次アーム間隔。周期境界での量子化を避ける目安）。現状スクリプト未使用"
- `types/phasefield/thresholds.json:117` "source": "経験則・要調整。凝固デンドライトのアーム間隔の桁の下限（急冷でも通常 0.1 µm 以上）。系・単位で要確認",
- `types/md/thresholds.json:78` "source": "経験則・要調整（要確認: 系・単位系のスケールに依存。MD が丸め誤差でドリフトする程度）",
- `types/dem/thresholds.json:11` "source": "経験則・要調整（fix check/timestep/gran 第 2 値の定義は manual で要確認）",
- `core/references/failures.md:13` | `detail` | 症状 → 原因の仮説（1 文）。確信が無ければ「要確認」を付す |
- `core/scripts/simcheck.py:142` failure = Failure("unknown", detail="fail の原因を分類できない（要確認）",
- `core/scripts/simcheck.py:506` # (subcategory, 正規表現, 確実か)。確実でない（他の原因もあり得る）ものは「要確認」を detail に付ける。
- `core/scripts/simcheck.py:564` detail = f"{cat}/{sub}" + ("" if sure else "（要確認: 他の原因の可能性）")
- `core/scripts/simcheck.py:569` "（要確認: resources_used と pbs.log を照合）", es_txt, "report")
- `lib/thermal/simthermal.py:77` """先端過冷度 ΔTc = (a V)^(1/n)（べき乗近似。a, n は KGT 等へのフィットで合金ごと。要確認）。"""
- `lib/thermal/simthermal.py:87` 文献（Hunt 1984, Gäumann 2001）で要確認。ΔTc<=ΔTn は核生成が起きず G_c=0。"""
- `lib/thermal/thermal-coupling.md:6` - **メッシュ比**: 熱メッシュ幅 Δx_th と CA セル Δx_CA の比を記録。CA セルが細かい（Δx_th > Δx_CA）なら温度は補間で作られた値で、CA の解像度は熱場の解像度を超えない。溶融池深さ・幅が熱メッシュで数セル以上あるか（目安は経験則・要確認）。
- `lib/lammps/simlammps.py:30` # (regex, category, subcategory, 説明)。上から最初に一致したものを採る。層の上流を先に。文言はバージョン依存（要確認）。
- `lib/lammps/simlammps.py:36` (r"Neighbor list overflow", "input", "parameter", "近接リストあふれ（neigh_modify one の不足。要確認）"),
- `lib/lammps/simlammps.py:203` return sc.Failure("input", "parameter", f"ERROR: {text[:100]}（要確認: 入力値・組合せの誤りと推定）",
