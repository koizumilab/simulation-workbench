# DEM: plan（P1–P3）

## system のキー
```yaml
system:
  description: ""
  particles: {shape: sphere, size_distribution: "", rmin: null, rmax: null, d50: null, density: null}   # schema.json 参照
  contact_model: "hertz-mindlin"      # 文字列。LAMMPS なら pair_coeff の組立（例 hertz/material + mindlin + rolling sds）を description に
  contact_params: {E: null, nu: null, e: null, mu_s: null, mu_r: null, surface_energy: null}   # 出典（キャリブレーション exp）を sources に
  container_size: null     # 最小の容器寸法 [m]（ガードレール dem.design.box_to_particle が使う）
  walls: {material: "", params: {}}
  scaling: {E_real: null, E_used: null, coarse_graining: null}   # 剛性スケーリング・粗視化の有無と比
  packing: {method: gravity, phi_target: null, seeds: []}
  fluid_coupling: null     # CFD-DEM の場合
  code: {name: lammps, version: ""}   # lammps | liggghts | yade | edem | mercurydpm | other（LAMMPS は GRANULAR パッケージ）
  sources: []
```

## 共有資源と job の差分
- job には `params` の差分（seed・Δt・μ・載荷速度など）だけを持たせ、input は基準 input + `-var` で生成する。充填体 restart などは参照 job の run を、複数 exp で使う資源はパス＋sha256 で参照（コピーしない）。
- 準静的解析は `params.quasistatic: true`、`params.e_ref`（KE 比の基準エネルギー [J]）、`params.loading_rate`（γ̇ [1/s]）、`params.confining_pressure` を記録する（ガードレール `dem.check.*` が使う）。

## QoI の定義（P1）
- QoI ごとに「測定方法」まで決める（例: 安息角 = 表面粒子の線形フィット、強度 = ピーク q/p）。許容差は seed 間 SE を見積もれる大きさで設定（`dem_seeds.py` で事前見積り）。
- 準静的 QoI か動的 QoI か（慣性数の要否）を P1 で決める。

## 典型的な exp
| kind | vary | QoI | 判定 |
|---|---|---|---|
| calibration | μ_s, μ_r, e | 安息角・かさ密度・せん断試験 vs 実験 | 実験の再現範囲 |
| convergence | Δt / Δt_crit（0.05–0.3） | QoI | 差 < seed 間 SE |
| convergence | 粒子数・容器/粒径比 | 応力・充填率・流量 | 1/N 依存なし |
| convergence | ヤング率（剛性スケーリング） | QoI | 準静的なら不変（E↓は Δt↑の代償） |
| convergence | 載荷速度（I 数） | 応力–ひずみ | 準静的域で不変 |
| convergence | 初期充填 seed 数 n | QoI の SE | SE < tol |
| comparison | 形状・粒度・摩擦・操作条件 | QoI | 差 > seed 間の U |

## verification.required の推奨
- 全 exp: V0, V1(Δt), V3（seed）, V5（重なり・エネルギー・慣性）
- calibration: + V6（キャリブレーション用と検証用の量を分ける）
- convergence: + V2 / V4
- 動的流れ（ホッパー・ミキサー）: V3 は時間平均のブロック平均、V5 は質量保存、V6 は流量

## 設計上の注意
- 独立な初期充填 n ≥ 3（推奨 5）。比較する条件間で seed 集合を揃えるか明記。
- 粗視化粒子（実粒子より大きい代表粒子）を使う場合は、スケーリング則と適用限界を aim に記す。
- 壁効果: 容器幅/粒径 ≥ 10–20、周期境界の検討。
- calibration は非一意（複数パラメータ組が同じ安息角を与える）→ 複数 QoI（安息角＋かさ密度＋流量など）で拘束。
- 充填段を共有するか独立にするか（共有すると充填ばらつきが条件間で相関 → 差の検出力は上がるが一般性は下がる）を design.notes に。
