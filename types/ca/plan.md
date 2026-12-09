# CA: plan（P1–P3）

## system のキー
```yaml
system:
  description: ""
  code: ExaCA
  version: ""                    # git hash / タグ
  backend: openmp                # serial | openmp | cuda | hip | sycl | other（Kokkos）
  problem_type: directional      # directional | single_melt_pool | from_file | other（ExaCA の型コードとの対応は要確認）
  temperature_source:
    type: analytic               # analytic | external
    depends_on_exp: null         # external: 上流 CFD exp id（design.depends_on にも書く）
    file_format: ""              # tm/tl/cr 形式など（要確認）
    sha256: ""
  material:
    name: ""
    liquidus: null               # K。熱解析と同じ出典（thermal-coupling.md §2）
    solidus: null
    freezing_range: null         # K
    interface_response: {}       # V(ΔT) の係数（形は要確認）と出典・適用温度範囲
    source: ""
  nucleation: {density: null, mean_undercooling: null, stdev_undercooling: null}   # 単位は要確認
  substrate: {type: "", mean_grain_size: null, orientation_file: ""}
  cell_size: null                # 単位は要確認（µm 想定）
  domain_cells: [nx, ny, nz]
  sources: []
```

## 典型的な exp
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

## verification.required の推奨
- 全 exp: V0, V1, V5
- convergence: + V2（セル・Δt）、V3（seed）、V4（領域・粒数）
- 本番 comparison: V2/V3/V4 は convergence exp への `depends_on`。+ V7（版・バックエンド・seed の記録）
- 外部温度データ: V1 に温度データ検査、`guardrails.json` の `ca.thermal.*` を通す
- 実験比較を結論に使う: + V6（EBSD・解析モデル）

## QoI と必要な検証
| QoI | 主な検証 | 注意 |
|---|---|---|
| 平均粒径・粒面積 | V2, V3, V4 | 粒数 ≥ `V4.grains_min`。境界に接する粒の扱い（`ca_grains.py --drop-border`） |
| アスペクト比・柱状/等軸 | V2, V3 | 定義（共分散の固有値比、閾値）を記録 |
| CET 位置・等軸晶率 | V3, V6（Hunt） | 核生成パラメータへの感度が大きい。calibration と検証データを分ける |
| 集合組織（極点図・IPF） | V3, V4, V6（EBSD） | 粒数が少ないと指標が不安定 |

## 設計上の注意
- セルサイズは**熱場の勾配長（溶融池寸法）**と**粒径**の両方を解像する必要がある。粒径がセル数個では収束しない（`V2.min_cells_per_diameter`）。
- 時間刻みは最大界面速度×dt/Δx（`V1.cfl_max`、`ca_thermal.py cfl`）で決める。セルを半分にしたら dt も合わせて小さく（軸を混ぜるなら別系列に分ける）。
- セル寸法を変えると核生成の位置分解能・粒の離散化が変わる。核生成密度は「体積密度」で入力し、セルあたりの確率が 1 を超えないか確認。
- 乱数 seed の本数・領域（粒数）・熱履歴の出力間隔を P3 で決める。計算量はセル数（領域/Δx³）に比例し、Δx を半分にすると 8 倍（3D）＋ステップ数 2 倍。
- 外部熱解析を使うときは `references/lib/thermal-coupling.md` の §1–§8 を P3 で確認（ガード `ca.thermal.depends_on`, `same_material_data`, `undercooling_not_doubled`, `resolution_ratio`）。
