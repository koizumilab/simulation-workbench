# CA: input

## 構成
基準 version: ExaCA 2.1.0（`overview.md`）。以下のキー・単位は 2.1.0 の `examples/README.md`・`examples/Inp_*.json`・`src/CAinputs.hpp`・`src/CAtemperature.hpp`・`src/CAparsefiles.cpp` による（**version 依存**）。
- ExaCA の入力は **JSON 入力ファイル 1 つ**＋材料ファイル（界面応答関数）＋方位ファイル＋（`FromFile` なら）温度ファイル＋（任意）基板 VTK。実行は `mpiexec -n <N> ExaCA input.json`（README）。バックエンド・実行ファイルのパスは `environment.yaml` から取る。
- 雛形: `templates/type/exaca_input.jsonc`（基準 1 つ。`//` 行は投入前に除く）。温度データの記録: `templates/type/thermal_transfer.json`、準備チェックリスト: `templates/type/temperature_checklist.md`。
- job は params の差分（セルサイズ・Δt・核生成・seed など）だけを持つ。入力 JSON・方位ファイル・材料ファイルは job 直下に作る。
- FLOW-3D の温度履歴は上流 CFD exp の成果物を**コピーせず** `depends_on` ＋パス＋sha256 で参照。変換結果（tm/tl/cr）と変換パラメータを `thermal_transfer.json` に。

## 問題タイプ（`SimulationType`、2.1.0）
| 値 | 温度源 | 主な QoI | 入力の要点 |
|---|---|---|---|
| `Directional` | 解析的（一定 G, R） | 柱状晶幅・CET（核生成あり） | `TemperatureData.G` [K/m]、`R` [K/s]（冷却速度）、`Nx/Ny/Nz`、基板は `SurfaceSiteFraction` / `SurfaceSiteDensity` / `GrainLocationsX,Y`+`GrainIDs` の排他 |
| `Spot` | 解析的（G, R 一定の単一半球スポット溶融。重なる多層スポットは 1.2 で deprecated、1.3 の後に削除: `examples/README.md`） | スポット内の粒構造 | `Domain.SpotRadius` [µm]（Nx/Ny/Nz は半径から決まる）、`MeanBaseplateGrainSize`・`MeanPowderGrainSize` |
| `FromFile` | 外部温度ファイル（FLOW-3D 等） | 実形状の粒構造・集合組織 | `NumberOfLayers`・`LayerOffset`、`TemperatureFiles`、`LayerwiseTempRead`、必要なら `TranslationCount` 系 |
| `SingleGrain` | 解析的（G, R, `InitUndercooling`） | 単一粒の成長 | `Substrate.GrainOrientation`、Nucleation 節は読まれない |
| `FromFinch` | Finch 連成 | | `ExaCA_ENABLE_FINCH=ON` のビルドが必要（本ワークベンチでは扱わない） |

## JSON の主要項目（2.1.0）
| 項目 | 内容・注意（出典: `examples/README.md`、`src/CAinputs.hpp`） |
|---|---|
| `SimulationType` | 上表。未知の値はエラー |
| `MaterialFileName` / `GrainOrientationFile` | 必須。材料ファイルは `{"function": cubic\|quadratic\|power\|exponential, "coefficients": {A,B,C,D}, "freezing_range": K, "velocity_cap": bool}`（2 相は `"phases": [..]` と相ごとの節＋`transformation`）。V=f(ΔT) は cubic: A·x³+B·x²+C·x+D、quadratic: A·x²+B·x+C、power: A·x^B+C、exponential: A·e^(B·x)+C（`src/CAinterfacialresponse.hpp`。`function` 省略時は cubic）。`velocity_cap: true` は ΔT を `freezing_range` で頭打ちにする。V・ΔT の単位はソースに明記が無い（A,B,C,D を Δt/Δx で正規化する実装なので V は長さ/時間、ΔT は K の想定。**要確認**） |
| `RandomSeed` | 省略時 0。job.yaml `seed` と一致させる |
| `Domain` | `CellSize` [µm]、`TimeStep` [µs]（**必須。自動設定ではない**）。`Nx,Ny,Nz`（Directional / SingleGrain）、`NumberOfLayers`・`LayerOffset`[セル]（FromFile / FromFinch）、`SpotRadius`（Spot） |
| `Nucleation` | `Density`（1e12 m⁻³ で正規化した値。10 → 1e13 m⁻³）、`MeanUndercooling` [K]、`StDev` [K]。**入力キーは `StDev`**（`examples/Inp_*.json`・`CAinputs.hpp`。`examples/README.md` の表は `StDevUndercooling` だが同ソースではログのラベル）。SingleGrain では読まれない |
| `TemperatureData` | 解析的型: `G` [K/m]・`R` [K/s]。FromFile: `TemperatureFiles`（list、層数より短ければ繰り返し）、`LayerwiseTempRead`、`TranslationCount`・`OffsetDirection`(`"X"`/`"Y"`)・`SpatialOffset`[セル]・`TemporalOffset`[µs]・`AlternatingDirection`、`XRegion`・`YRegion`[m]。`InitUndercooling` [K, ≥0] |
| `Substrate` | 上表と `exaca_input.jsonc`。`MeanBaseplateGrainSize`/`MeanPowderGrainSize` [µm]（cell size 以上）、`SubstrateFilename`（.vtk。`MeanBaseplateGrainSize` と排他）、`BaseplateTopZ` [m]・`BaseplateBottomZ` [m]（基板の上端・下端の z。`BaseplateBottomZ` は FromFile / FromFinch で、未指定なら温度データの最小 Z を基板下端とみなし、指定する場合は温度データの最小 Z より小さくする（`examples/README.md`））、`ExtendSubstrateThroughPowder`、`InitOctahedronSize` ∈ [0,1)。deprecated（2.1.0）: `MeanSize`（→`MeanBaseplateGrainSize`）、`PowderDensity`（→`MeanPowderGrainSize`）、`PowderFirstLayer`（廃止 → `BaseplateTopZ`）、`FractionSurfaceSitesActive`（→密度に変換）。旧キーは Warning で通るが結果が変わり得るので使わない |
| `Printing` | 省略するとログのみ。`PathToOutput`（**末尾に区切り `/` が必要**。出力名は連結で作られる）・`OutputFile`（接頭辞。必須）、`PrintBinary`（既定 ASCII）、`PrintExaConstitSize`（0 で無効）、`Intralayer{Increment, Fields, PrintIdleFrames}`、`Interlayer{Layers\|Increment, Fields}`。`Fields` の名前は `exaca_input.jsonc` に列挙（未知の名前はエラー）。出力例: `Inp_DirSolidification.json` は `TestProblemDirS.vtk` と `.json`（README） |

## 付属の例（2.1.0）
`examples/` に `Inp_DirSolidification.json`・`Inp_SpotMelt.json`（と Small 系）、`Inp_SmallSpotMelt_Steel{1,2}phase.json`（316L の 1 相/2 相）、外部データを要する `Inp_SingleLine.json`・`Inp_SingleLineTranslate.json`・`Inp_TwoLineTwoLayer.json`（[ExaCA-Data](https://github.com/LLNL/ExaCA-Data)）、Finch 連成 3 件。材料 `examples/Materials/`（Inconel625, SS316 系）、方位・基板 `examples/Substrate/`。スモークテストは `Inp_DirSolidification.json`（`setup.md`）。

## セルサイズ・時間刻み
- セルサイズ: 溶融池寸法・勾配長と粒径の両方を解像（`V2.min_cells_per_diameter`）。熱メッシュとの比を記録（`references/lib/thermal-coupling.md` §1）。
- 時間刻み: `V1.cfl_max` 以下（最大 V(ΔT) × dt / Δx）。`TimeStep` [µs] は必須の入力（2.1.0。自動設定ではない）。`ca_thermal.py cfl` の `--cell-size` と `--dt` は同じ長さ・時間単位系で渡す（m/s の V と合わせるなら m と s）。`uv run python scripts/ca_thermal.py cfl --coef A B C D --dT <最大過冷度> --cell-size .. --dt ..`。

## 核生成
- 核生成密度（ExaCA 入力は 1e12 m⁻³ で正規化）・平均過冷度・標準偏差は有効パラメータ（出典: 文献/EBSD でキャリブレーション）。領域あたりの総核数 = 密度 × 凝固体積（セルあたり確率が 1 以下か確認）。calibration と検証のデータを分ける。
- 解析的な CET との対応: Hunt 判定は `ca_thermal.py rates --n0 .. --dtn .. (--dtc | --a --n)`（`check.md` V6）。

## 基板・方位
- 基板: Directional は底面の種の入れ方（`SurfaceSiteFraction` / `SurfaceSiteDensity` / 手動）のどれか 1 つ。`SurfaceSiteDensity` はセル・領域を変えても粒位置が保たれるので convergence では密度指定が望ましい（2.1.0 `examples/README.md`）。Spot / FromFile は `MeanBaseplateGrainSize` か `SubstrateFilename`（VTK）の一方。
- 方位ファイル（2.1.0）: 1 行目が方位数、以降 1 行 9 値（立方晶 <001> の 3 単位ベクトル）。GrainID は順に対応し、足りなければ再利用される（`examples/Substrate/GrainOrientationVectors.csv` は 10000 方位）。同ディレクトリに Euler 角（Bunge ZXZ）・IPF-Z RGB 形式のファイルもあるが `GrainOrientationFile` が受ける形式は 9 値ベクトル（他の形式の用途は要確認）。方位数が少ないと集合組織指標が離散化の影響を受ける。

## 温度データ形式（ExaCA 2.1.0 の `FromFile`）
出典: `examples/README.md`（FromFile 節）・`src/CAparsefiles.cpp`・`src/CAtemperature.hpp`。
- 列は先頭 6 列 `x, y, z, tm, tl, cr` の順（ASCII のヘッダ行で検査。大文字小文字・空白は無視、`tl` は `ts`、`cr` は `r` でも可。6 列目以降は無視）。ASCII はカンマ区切り。ファイル名に `.catemp` を含むとバイナリ（倍精度 6 値/点）扱いになるため、CSV にこの文字列を入れない。
- 単位: x,y,z [m]、tm・tl [s] は公式（`examples/README.md`「meters and seconds are the units」）。cr [K/s] のみ公式未記載で、換算式からの推定（要確認）。実装は `round((x−xmin)/CellSize)`・`round(t/TimeStep)` でセル・ステップ化。tm=融解（液相線を上回った）時刻、tl=液相線を下回った時刻。同一点の再溶融は複数行。
- 層ごとのファイルは `TemperatureFiles` に並べる（層数より短ければ繰り返し）。`LayerwiseTempRead: true` は層ごとに読んで捨てる。
- 温度履歴 CSV（x,y,z,t,T）からの変換: `uv run python scripts/ca_thermal.py convert --csv hist.csv --tliq K --tsol K --cols x y z t T --cycle last --record thermal_transfer.json --out tmtlcr.csv`（出力ヘッダは `x,y,z,tm,tl,cr`）。範囲チェックのみ: `ca_thermal.py check --file ... --cols ...`。純粋計算は `simthermal.py`（lib/thermal）。

## 点検表（dry-check）
| 項目 | 確認 |
|---|---|
| キー名・型 | 使う version の `examples/` と照合（2.1.0: `StDev`、`TimeStep` 必須）。未知キーの扱い（警告かエラーか）は要確認 |
| 単位 | セル [µm]・時間刻み [µs]・G [K/m]・R [K/s]・密度（1e12 m⁻³ 正規化）・温度ファイルの座標 [m]・時間 [s] |
| 温度データ | `ca_thermal.py check`（有限・tm<tl・cr>0・出力間隔比）。`thermal_transfer.json` の source/frame/interpolation/remelt を記入 |
| 領域と温度場 | 領域が温度データの座標範囲を覆う（`--bbox`）。未溶融域の扱い |
| 時間刻み | `ca_thermal.py cfl` で `V1.cfl_max` 以下 |
| 核生成 | 総核数・セルあたり確率、seed |
| 基板・方位 | 方位ファイルの存在・形式（1 行目=方位数、9 値/行）、基板粒径（cell size 以上）、基板指定が排他の 1 つだけ |
| 出力 | 粒 ID 等の出力設定、`ca_check.py` が見るファイル（`ca_patterns.py` の outputs）が出るか |
| job 間差分 | vary と seed 以外の差なし（`diff`）。|
| ガード | `ca.thermal.output_interval / liquidus_crossing / remelt_policy / provenance / frame / interpolation`（`guardrails.json`） |
