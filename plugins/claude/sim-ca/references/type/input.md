# CA: input（P4）

## 構成
- ExaCA の入力は **JSON 入力ファイル 1 つ**＋材料ファイル（界面応答関数の係数）＋方位ファイル（結晶方位ベクトル）＋（外部温度データなら）温度ファイル。実行は `ExaCA input.json` の形（要確認）。
- 雛形: `templates/exaca_input.jsonc`（基準 1 つ。問題タイプ別の節をコメントで切替。**キー名はすべて要確認**: 実版の `examples/` で照合し、コメント行（`//`）は投入前に除く）。温度データの記録: `templates/thermal_transfer.json`、準備チェックリスト: `templates/temperature_checklist.md`。
- job は params の差分（セルサイズ・Δt・核生成・seed など）だけを持つ。入力 JSON・方位ファイル・材料ファイルは job 直下に作る。
- FLOW-3D の温度履歴は上流 CFD exp の成果物を**コピーせず** `depends_on` ＋パス＋sha256 で参照。変換結果（tm/tl/cr）を変換パラメータを `thermal_transfer.json` に。

## 問題タイプ（キー名・型コードは要確認）
| 種類 | 温度源 | 主な QoI | 入力の要点 |
|---|---|---|---|
| 一方向凝固 | 解析的（一定 G, R） | 柱状晶幅・CET（核生成あり） | G [K/m]、R（速度か冷却速度かを版で確認）、領域、核生成 |
| 単一溶融池 | 解析的（移動熱源の形状・速度） | 溶融池内の粒構造 | 溶融池形状・走査速度・基板 |
| 外部温度データ（多層/多パス） | 外部（FLOW-3D 等） | 実形状の粒構造・集合組織 | 点ごとの融解時刻・液相線通過時刻・冷却速度、層ごとのファイル |

## JSON の主要項目（グループ名・キー名は要確認）
| 項目 | 内容・注意 |
|---|---|
| 問題タイプ | 上表。型コード（文字）と対応を実版で確認 |
| 材料ファイル名 / 方位ファイル名 | 材料: V(ΔT) の係数 A,B,C,D（形・単位は要確認）、凝固温度範囲 |
| 乱数 seed | job.yaml `seed` と一致させる |
| 領域 | セルサイズ（単位要確認）、時間刻み（要確認: 未指定なら自動か）、nx/ny/nz |
| 核生成 | 密度（体積密度。単位は 10^12 m⁻³ 等、要確認）、平均過冷度 [K]、標準偏差 [K] |
| 基板 | 粒径（平均）、表面サイト率、粉末層の扱い（要確認）、ベースプレートの粒 ID |
| 温度データ | 解析的: G・R。外部: ファイル名リスト、層ごとの読み込み方式（要確認） |
| 出力 | 出力パス・名前・形式（バイナリ/テキスト）、出力する場（粒 ID・層 ID・方位等）、中間出力 |

## セルサイズ・時間刻み
- セルサイズ: 溶融池寸法・勾配長と粒径の両方を解像（`V2.min_cells_per_diameter`）。熱メッシュとの比を記録（`references/lib/thermal-coupling.md` §1）。
- 時間刻み: `V1.cfl_max` 以下（最大 V(ΔT) × dt / Δx）。ExaCA が dt を自動設定するか入力するかは要確認。`uv run python scripts/ca_thermal.py cfl --coef A B C D --dT <最大過冷度> --cell-size .. --dt ..`。

## 核生成
- 核生成密度・平均過冷度・標準偏差は有効パラメータ（出典: 文献/EBSD でキャリブレーション）。領域あたりの総核数 = 密度 × 凝固体積（セルあたり確率が 1 以下か確認）。calibration と検証のデータを分ける。
- 解析的な CET との対応: Hunt 判定は `ca_thermal.py rates --n0 .. --dtn .. (--dtc | --a --n)`（`check.md` V6）。

## 基板・方位
- 基板: 粒径分布・方位（ランダム/集合組織）。方位ファイルの形式（行ごとの方向余弦など）は要確認。方位数が少ないと集合組織指標が離散化の影響を受ける。

## 温度データ形式（要確認）
- 想定: 点ごとに (x, y, z, tm=融解時刻, tl=液相線通過時刻, cr=冷却速度)。単位（座標・時間）・ヘッダ有無・層ごとのファイル分割・座標の向きは実版で確認。
- 温度履歴 CSV（x,y,z,t,T）からの変換: `uv run python scripts/ca_thermal.py convert --csv hist.csv --tliq K --tsol K --cols x y z t T --cycle last --record thermal_transfer.json --out tmtlcr.csv`。範囲チェックのみ: `ca_thermal.py check --file ... --cols ...`。純粋計算は `simthermal.py`（lib/thermal）。

## 点検表（dry-check）
| 項目 | 確認 |
|---|---|
| キー名・型 | 実版の `examples/` と照合。未知キーの警告/エラーの出方（要確認） |
| 単位 | セル・時間刻み・G・R・密度・座標・時間（ExaCA と温度データ） |
| 温度データ | `ca_thermal.py check`（有限・tm<tl・cr>0・出力間隔比）。`thermal_transfer.json` の source/frame/interpolation/remelt を記入 |
| 領域と温度場 | 領域が温度データの座標範囲を覆う（`--bbox`）。未溶融域の扱い |
| 時間刻み | `ca_thermal.py cfl` で `V1.cfl_max` 以下 |
| 核生成 | 総核数・セルあたり確率、seed |
| 基板・方位 | 方位ファイルの存在・形式、基板粒径 |
| 出力 | 粒 ID 等の出力設定、`ca_check.py` が見るファイル（`ca_patterns.py` の outputs）が出るか |
| job 間差分 | vary と seed 以外の差なし（`diff`）。|
| ガード | `ca.thermal.output_interval / liquidus_crossing / remelt_policy / provenance / frame / interpolation`（`guardrails.json`） |
