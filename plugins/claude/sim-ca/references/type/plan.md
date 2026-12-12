# CA: plan（aim / system / design）

基準 version は ExaCA 2.1.0（`overview.md`）。キー・単位は 2.1.0 の `examples/`・`src/` による（version 依存）。

## aim（design-aim）
- QoI は `schema.json` の `qoi_names`（平均粒径・粒面積・アスペクト比・柱状/等軸晶分率・CET 高さ・集合組織指標 など）から選び、定義（粒径は面積円相当径か、境界粒の扱い、アスペクト比の定義）を aim に書く。
- ばらつきを伴う QoI なので tolerance は seed 間 SE（`V3.rel_se_max`）と粒数（`V4.grains_min`）を踏まえて置く。
- kind は convergence（セル・Δt・seed・領域・熱解析格子）/ calibration（核生成を EBSD・既知の CET に合わせる）/ comparison（G・R、パワー・速度、走査戦略、解析モデル比較）。典型的な組み合わせは下の「design」の表。
- 本番 comparison は収束を保証する convergence exp を `design.depends_on` で参照する。

## system（collect-properties / define-system）
必要な物性・パラメータの一覧・調べ方・標準単位は `references/type/properties.md`（collect-properties は `<workspace>/properties/<system>.csv` へ、define-system は verified 行から採用値を選ぶ）。`system.property_refs`（{パラメータ: CSV の行 id}）と `system.assumptions` でトレースする。核生成パラメータは物性ではなく有効値（キャリブレーション結果）。

### system のキー
```yaml
system:
  description: ""
  code: {name: ExaCA, version: ""}   # name・version 必須（未確認は "unknown"）。version はタグ（基準は 2.1.0）または git hash。environment.yaml の code と一致させる
  backend: openmp                # serial | openmp | cuda | hip | sycl | other（Kokkos。environment.yaml のエントリと一致）
  problem_type: directional      # directional | spot | from_file | single_grain | from_finch | other（schema.json の enum。2.1.0 の SimulationType に 1 対 1）
  temperature_source:
    type: analytic               # analytic | external
    depends_on_exp: null         # external: 上流 CFD exp id（design.depends_on にも書く）
    file_format: ""              # external: "ExaCA 2.1.0 FromFile: x,y,z,tm,tl,cr（ASCII CSV）" など
    sha256: ""
  material:
    name: ""
    liquidus: null               # K。熱解析と同じ出典（thermal-coupling.md §2）
    solidus: null
    freezing_range: null         # K（材料ファイルの freezing_range と一致させる）
    interface_response: {}       # 材料ファイルの内容: function(cubic|quadratic|power|exponential), coefficients(A,B,C,D), freezing_range, velocity_cap と出典・適用温度範囲
    source: ""
  nucleation: {density: null, mean_undercooling: null, stdev_undercooling: null}   # 記録の単位は properties.md（density は m^-3）。ExaCA 入力は Density を 1e12 m^-3 で割った値
  substrate: {type: "", mean_grain_size: null, orientation_file: ""}
  cell_size: null                # 記録の単位は μm（ExaCA 入力の Domain.CellSize と同じ）
  domain_cells: [nx, ny, nz]
  properties_required: true  # 物性値が不要な exp（収束試験など）は false + properties_waiver_reason（理由）。design-aim で確認
  properties_file: ""            # 物性値 CSV（<workspace>/properties/<system>.csv）
  property_refs: {}              # {パラメータ: CSV の行 id}
  assumptions: {}                # {パラメータ: 理由}
  sources: []
```

### problem_type と ExaCA 2.1.0 の `SimulationType`
| problem_type | SimulationType（2.1.0） | 備考 |
|---|---|---|
| directional | `Directional` | 一定の G [K/m]・R [K/s]、底面の基板から成長 |
| spot | `Spot` | スポット溶融（解析的 G・R の単一溶融池）。`Domain.SpotRadius`。移動熱源の解析的な単一溶融池は 2.1.0 に無い（単一ライン等は `from_file`、`examples/` の `Inp_SingleLine.json`） |
| from_file | `FromFile` | 外部温度ファイル（x,y,z,tm,tl,cr）。単一ライン・多層・多パスもここ。`input.md` |
| single_grain | `SingleGrain` | 単一粒の成長（`Nucleation` は読まれない。`InitUndercooling` 必須） |
| from_finch | `FromFinch` | Finch 連成（`ExaCA_ENABLE_FINCH=ON`、本ワークベンチでは未対応） |
| other | — | 上記に当たらないもの。`SimulationType` を `design.notes` に書く |

## design（design-conditions）
- vary は原則 1 軸。選び方: convergence は数値パラメータ 1 軸（セル・Δt・seed・領域・熱解析格子）、comparison は物理条件 1 軸（G・R、パワー・速度、走査戦略）。
- **hypothesis**（`design.hypothesis`）は vary がどの QoI をどう動かすかの予想と根拠。例:
  - 「セルを 2.0→1.0 μm に細かくすると平均粒径は 5% 以内で変わらない（粒径がセル 10 個以上で解像済みの見込み。`V2.min_cells_per_diameter`）」
  - 「G を 5e5→2e5 K/m に下げると、同じ R で等軸晶率が上がり CET 位置が下がる（Hunt 判定の予測と同方向）」
- 資源見積もり: 計算量はセル数（領域/Δx³）に比例。Δx を半分にすると 8 倍（3D）＋ステップ数 2 倍。GPU はデバイスメモリが領域上限（型番ごと）。上限とバックエンドは `environment.yaml` と `setup.md` から取る。

### 典型的な exp
| kind | vary | QoI | 判定 |
|---|---|---|---|
| convergence | セルサイズ（比 ≥ 1.3〜2、時間刻みは V·dt/Δx 一定） | 平均粒径・アスペクト比・集合組織指標 | 差 < tolerance |
| convergence | 時間刻み（セル固定） | 同上 | 差 < tolerance |
| convergence | seed（n≥3、推奨 5） | 平均粒径・粒数 | SE < tolerance（`V3.rel_se_max`） |
| convergence | 領域サイズ（粒数 ≥ `V4.grains_min`） | 粒径分布 | 差 < tolerance |
| convergence | 熱解析の格子・出力間隔（external） | CET 位置・粒径 | 差 < tolerance |
| calibration | 核生成密度・平均過冷度（EBSD・既知の CET に合わせる） | 粒径・等軸晶率 | 参照誤差内 |
| comparison | G・R（G/R, G·R）、パワー・速度、走査戦略 | 粒径・柱状/等軸・集合組織 | 差 > U |
| comparison | 解析モデル（Hunt/KGT）との比較 | CET の位置 | 解析との差 < tolerance |

### verification.required の推奨
- 全 exp: V0, V1, V5
- convergence: + V2（セル・Δt）、V3（seed）、V4（領域・粒数）
- 本番 comparison: V2/V3/V4 は convergence exp への `depends_on`。+ V7（version・バックエンド・seed の記録）
- 外部温度データ: V1 に温度データ検査、`guardrails.json` の `ca.thermal.*` を通す
- 実験比較を結論に使う: + V6（EBSD・解析モデル）

### QoI と必要な検証
| QoI | 主な検証 | 注意 |
|---|---|---|
| 平均粒径・粒面積 | V2, V3, V4 | 粒数 ≥ `V4.grains_min`。境界に接する粒の扱い（`ca_grains.py --drop-border`） |
| アスペクト比・柱状/等軸 | V2, V3 | 定義（共分散の固有値比、閾値）を記録 |
| CET 位置・等軸晶率 | V3, V6（Hunt） | 核生成パラメータへの感度が大きい。calibration と検証データを分ける |
| 集合組織（極点図・IPF） | V3, V4, V6（EBSD） | 粒数が少ないと指標が不安定 |

### 設計上の注意
- セルサイズは**熱場の勾配長（溶融池寸法）**と**粒径**の両方を解像する必要がある。粒径がセル数個では収束しない（`V2.min_cells_per_diameter`）。
- 時間刻みは最大界面速度×dt/Δx（`V1.cfl_max`、`ca_thermal.py cfl`）で決める。セルを半分にしたら dt も合わせて小さく（軸を混ぜるなら別系列に分ける）。
- セル寸法を変えると核生成の位置分解能・粒の離散化が変わる。核生成密度は「体積密度」で入力し、セルあたりの確率が 1 を超えないか確認。
- 乱数 seed の本数・領域（粒数）・熱履歴の出力間隔を design で決める。計算量はセル数（領域/Δx³）に比例し、Δx を半分にすると 8 倍（3D）＋ステップ数 2 倍。
- 外部熱解析を使うときは `references/lib/thermal-coupling.md` の §1–§8 を design で確認（ガード `ca.thermal.depends_on`, `same_material_data`, `undercooling_not_doubled`, `resolution_ratio`）。
