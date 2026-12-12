# CFD: plan（aim / system / design）

skill はこの md の該当節を読む。

## aim（design-aim）
- QoI（抗力/揚力係数、圧力損失、Nu、流量、速度プロファイル、再付着長、St。熱流体: 最高温度、溶融池寸法、液相率、凝固時間、冷却速度・G・R）ごとに、平均の定義（時間/面積/質量流量平均）・参照量（ρ, U, L, A, 基準温度）・tolerance を決め metadata に残す。
- 熱履歴を下流（ExaCA/MICRESS）へ渡す exp は、aim に下流の入力要件（出力間隔・範囲・全履歴）を書く（`analyze.md`、`references/lib/thermal-coupling.md`）。
- 熱流体の QoI が絶対温度か溶融池寸法かで、熱源吸収率への感度が異なる（吸収率は不確かさの大きい調整パラメータ）。

## system（collect-properties / define-system）
物性値の一覧・単位・出典の種類は `references/type/properties.md`。collect-properties が `properties/<system>.csv` に集め、define-system が verified 行から採用値を選んで `system` を確定する。採用値は `system.property_refs`（{パラメータ: CSV の行 id}）でトレースし、CSV 値を採らなかった/仮定したパラメータは `system.assumptions`（{パラメータ: 理由}）に書く。

### system のキー
```yaml
system:
  description: ""
  geometry: {source: "", characteristic_length: null, domain: {}}   # 上流/下流/側方の距離（代表長さの倍数）
  fluid: {name: "", rho: null, mu: null, cp: null, k: null, beta: null, dsigma_dT: null,
          liquidus: null, solidus: null, latent_heat: null}
  nondimensional: {Re: null, Ma: null, Pr: null, Pe: null, Ra: null, Ste: null, Marangoni: null}   # cfd_thermal.py numbers
  physics: {compressible: false, steady: true, energy: false, conjugate_heat: false, phase_change: false,
            free_surface: false, surface_tension: false, marangoni: false, evaporation: false, radiation: false, multiphase: null}
  turbulence: {model: kOmegaSST, wall_treatment: low-Re}   # laminar/RANS/LES(WALE, Smagorinsky)/DES/DNS。wall_treatment は cfd_mesh.py --wall auto が読む
  heat_source: {type: "", absorptivity: null, beam_radius: null, power_ref: ""}   # レーザー等
  boundary_conditions: {inlet: "", outlet: "", walls: "", others: ""}
  code: {name: flow3d, version: ""}  # name・version 必須（未確認は "unknown"）。name: flow3d | openfoam | fluent（schema.json の enum）。version は必須。結果の比較は version が同じ exp 内のみ（下記）
  properties_required: true  # 物性値が不要な exp（収束試験など）は false + properties_waiver_reason（理由）。design-aim で確認
  properties_file: ""                # 採用した properties CSV のパス。下流の組織計算と同じファイル（ハッシュは熱履歴 meta.yaml の properties_ref）
  property_refs: {}                  # {パラメータ: properties CSV の行 id}
  assumptions: {}                    # {パラメータ: 理由}
  sources: []
```
job.yaml `params` の典型キー: `mesh_size, dt, cfl, laser_power, scan_speed, inlet_velocity, wall_temperature, output_interval`（schema.json）。

### system の埋め方・注意
- **コードの version**: `system.code.version` に記録（FLOW-3D は solver・モデル version、OpenFOAM は `WM_PROJECT_VERSION`（ESI/Foundation の系統も）、Fluent は release）。version が結果を変え得る箇所（FLOW-3D の入力キー名・モデルの既定・ログ文言・出力ファイル名、OpenFOAM の functionObject 構文）は **version 依存**。**結果の比較は `system.code.version` が同じ exp 内でのみ行う**。version・バックエンド（CPU/GPU ソルバー）・ライセンス数・資源の上限は `environment.yaml` と `setup.md` から取り、この md に値を埋め込まない。
- **GPU 有無**: FLOW-3D の GPU ソルバーと CPU ソルバーは対応する物理モデル・数値手法が異なり得る（要確認）。バックエンドが異なる job を同じ exp で比較しない。バックエンドを変えたら V7 で QoI の一致を確認。
- 物性（温度依存 ρ, cp, k, μ, 固相線・液相線・潜熱, dσ/dT）は出典と範囲を CSV に。組織計算（ExaCA/MICRESS）へ渡す場合は**下流と同じ properties CSV**（`system.properties_file`）を参照する。sha256 は熱履歴 `meta.yaml` の `properties_ref`（パス+sha256）に記録し、下流と照合する。
- 熱源の吸収率は材料物性ではなく調整パラメータ。`assumptions` に根拠（校正の有無）を書く。
- 無次元数（`cfd_thermal.py numbers`）で支配的な物理（拡散/対流/Marangoni/浮力）を確認し、不要なモデルを入れない。
- system に OpenFOAM/Fluent の乱流入口量（I, 長さ尺度）、壁処理も入れる。

## design（design-conditions）
### 典型的な exp（vary の選び方）
| kind | vary | QoI | 判定 |
|---|---|---|---|
| convergence | 格子（3 水準、r ≥ 1.3） | Cd, Δp, Nu など | GCI_fine < tolerance、漸近域 |
| convergence | Δt（CFL） | 平均 QoI・St | 差 < tolerance |
| convergence | 領域サイズ・境界位置 | QoI | 差 < tolerance |
| convergence | 平均化時間 | 平均 QoI の SE | SE < tolerance |
| convergence | 格子（熱流体: 熱源域のセル数 3 水準） | 最高温度、溶融池寸法（深さ・幅・長さ）、冷却速度 | GCI_fine < tolerance。局所量（冷却速度・G）は積分量より遅い |
| convergence | Δt（熱流体: 熱源通過時間 / 相変化に対する刻み、最大 dt の上限） | 同上 | 差 < tolerance |
| calibration | 熱源の吸収率・分布（実験の溶融池寸法に合わせる） | 溶融池寸法 | 参照誤差内（吸収率は調整パラメータである旨を記録） |
| calibration | 乱流モデル・壁関数・モデル定数 | ベンチマーク/実験 | 参照誤差内 |
| comparison | 形状・Re・境界条件・設計案 | QoI | 差 > U |

### verification.required の推奨
- 全 exp: V0, V1, V5（質量収支・y+。熱流体はエネルギー収支）
- convergence: + V2（格子/Δt）または V4（領域）
- 非定常乱流（LES/URANS で平均量）: + V3
- 新規の設定・モデル: + V6（ベンチマーク）

### 設計上の注意
- 格子収束では格子を幾何学的に相似に細分化（全方向に同じ比）。y+ が水準間で変わるとモデル側の挙動が変わる → 壁処理と整合する範囲で。
- LES は格子が SGS モデルの一部なので「格子収束」は RANS と意味が違う（解像乱流エネルギー比 > 80%、Pope 基準）。
- 平均化時間は流通時間（FTT = L/U）で表し、過渡除去 + 統計平均の両方を見積もる。
- 格子水準は事前に `cfd_grid.py` で h と r（≥ 1.3）を確認。y+ 方針（低 Re / 壁関数）を system で決め、全水準で維持する。
- 検証 exp の順序: 格子（GCI）→ Δt → 領域 → 平均化時間。本番 exp は `depends_on` で参照し、格子は GCI_fine が tolerance 内の水準を採用（安全側に 1 段上）。

### 熱流体の設計上の注意
- 熱流体は **エネルギー収支を V5 の必須**に含める。溶融池は温度範囲（最高温度）と溶融池寸法の格子収束（V2）を必ず取る（温度場は速度場より格子依存が大きい）。

### job 構成（DRY）
- job は `params` の差分（mesh_size, dt, laser_power, scan_speed 等）だけを持ち、input は生成スクリプトで作る（手でコピーして編集しない）。
- 複数 exp で使う資源（物性 DB・共通メッシュ）は metadata にパス + sha256 で参照（コピーしない）。
- 資源見積もり: 格子規模・同時 job 数の上限は `environment.yaml`（smoke test の実測・ライセンス数）から取る。

### hypothesis（`design.hypothesis`）
vary がどの QoI をどう動かすかの予想と根拠。結果の解釈（analyze）で照合する。
- 例（格子）: 「熱源域のセル幅を細かくすると最高温度は上がり、溶融池深さは漸近値に近づく（差は tolerance 以内に入る水準がある）。根拠: 熱源径に対する解像が粗いと局所のピーク温度が鈍る」
- 例（calibration）: 「吸収率を上げると溶融池深さ・幅が単調に増え、実験の溶融池寸法と一致する値が範囲内にある。根拠: 実効入熱 ηP の増加」
