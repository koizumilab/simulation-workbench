# DEM: plan（aim / system / design）

skill は該当節を読む: `design-aim` → aim、`collect-properties`・`define-system` → system、`design-conditions` → design。

## aim（design-aim）

### QoI の定義
- QoI ごとに「測定方法」まで決める（例: 安息角 = 表面粒子の線形フィット、強度 = ピーク q/p）。許容差は seed 間 SE を見積もれる大きさで設定（`dem_seeds.py` で事前見積り）。
- 準静的 QoI か動的 QoI か（慣性数の要否）を aim で決める。
- 粗視化粒子（実粒子より大きい代表粒子）を使う場合は、スケーリング則と適用限界を aim に記す。

## system（collect-properties / define-system）
必要な物性は `properties.md`（`schema.json` の `property_names`）。CSV（`<workspace>/properties/<system>.csv`）の verified 行を `system.property_refs`（{パラメータ: 行 id}）で参照し、キャリブレーション値・スケーリング値など CSV に無い採用値は `system.assumptions`（{パラメータ: 理由}）に書く。接触パラメータは実物性でなく有効パラメータ（出典 = キャリブレーション exp）。

### system のキー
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
  code: {name: lammps, version: ""}   # name・version 必須（未確認は "unknown"）。lammps | liggghts | yade | edem | mercurydpm | other（LAMMPS は GRANULAR パッケージ）。version は environment.yaml の code.version と一致させる
  properties_required: true  # 物性値が不要な exp（収束試験など）は false + properties_waiver_reason（理由）。design-aim で確認
  properties_file: ""        # 物性値 CSV（<workspace>/properties/<system>.csv）
  property_refs: {}          # {パラメータ: CSV の行 id}
  assumptions: {}            # {パラメータ: 理由}
  sources: []
```

### code の version（version 依存）
- バックエンド・実行ファイル・version・GPU・資源上限は `environment.yaml`（`setup-environment`、`setup.md`）が正本。ここに値を埋め込まず、`system.code.version` へは environment.yaml の値を写す。**結果の比較は version が同じ exp 内でのみ行う**（version を跨ぐ比較は別 exp とし、差を version 差として扱う）。
- LAMMPS の version 依存（version を併記して記録）: GRANULAR パッケージの有無、`pair_style granular` の接触モデル・サブモデル名と係数順・既定値、`fix wall/gran` の書式、restart での接触履歴の扱い、ログ文言・thermo 列。旧 `gran/*` スタイルの存続も version 依存。
- GPU/KOKKOS パッケージの有無: **GRANULAR の全 style が GPU/KOKKOS 対応とは限らない**。GPU の有無（バックエンド・型番）で丸め・総和順が変わり軌道が分岐する。QoI は統計量で比較し（V3/V7）、同一 exp ではバックエンドを固定する。

## design（design-conditions）

### 典型的な exp
| kind | vary | QoI | 判定 |
|---|---|---|---|
| calibration | μ_s, μ_r, e | 安息角・かさ密度・せん断試験 vs 実験 | 実験の再現範囲 |
| convergence | Δt / Δt_crit（0.05–0.3） | QoI | 差 < seed 間 SE |
| convergence | 粒子数・容器/粒径比 | 応力・充填率・流量 | 1/N 依存なし |
| convergence | ヤング率（剛性スケーリング） | QoI | 準静的なら不変（E↓は Δt↑の代償） |
| convergence | 載荷速度（I 数） | 応力–ひずみ | 準静的域で不変 |
| convergence | 初期充填 seed 数 n | QoI の SE | SE < tol |
| comparison | 形状・粒度・摩擦・操作条件 | QoI | 差 > seed 間の U |

### 共有資源と job の差分
- job には `params` の差分（seed・Δt・μ・載荷速度など）だけを持たせ、input は基準 input + `-var` で生成する。充填体 restart などは参照 job の run を、複数 exp で使う資源はパス＋sha256 で参照（コピーしない）。
- 準静的解析は `params.quasistatic: true`、`params.e_ref`（KE 比の基準エネルギー [J]）、`params.loading_rate`（γ̇ [1/s]）、`params.confining_pressure` を記録する（ガードレール `dem.check.*` が使う）。

### hypothesis の立て方
`design.hypothesis` に「vary が QoI をどう動かすか」と根拠（機構・文献・先行 exp）を書く。例:
- 「μ_r を 0.05→0.3 に上げると安息角が増す（転がり抵抗が粒子の回転を抑え堆積斜面が急になる）。calibration の目標域に入る μ_r を探す」
- 「Δt/Δt_crit を 0.3→0.05 に下げても準静的 QoI は seed 間 SE 内で不変（慣性が小さいため）。変わるなら接触が過剰に重なっている」

### verification.required の推奨
- 全 exp: V0, V1(Δt), V3（seed）, V5（重なり・エネルギー・慣性）
- calibration: + V6（キャリブレーション用と検証用の量を分ける）
- convergence: + V2 / V4
- 動的流れ（ホッパー・ミキサー）: V3 は時間平均のブロック平均、V5 は質量保存、V6 は流量

### 設計上の注意
- 独立な初期充填 n ≥ 3（推奨 5）。比較する条件間で seed 集合を揃えるか明記。
- 壁効果: 容器幅/粒径 ≥ 10–20、周期境界の検討。
- calibration は非一意（複数パラメータ組が同じ安息角を与える）→ 複数 QoI（安息角＋かさ密度＋流量など）で拘束。
- 充填段を共有するか独立にするか（共有すると充填ばらつきが条件間で相関 → 差の検出力は上がるが一般性は下がる）を design.notes に。

### job 構成・資源見積もり
- 計算量 ∝ 粒子数 × ステップ数（物理時間 / Δt）。粒子数・walltime の上限は `environment.yaml` の資源上限と smoke test の実測から取る（`run.md`「資源見積り」）。
- GPU が無い環境では `design.pbs` に `ngpus` を入れず CPU（MPI）で進める。
