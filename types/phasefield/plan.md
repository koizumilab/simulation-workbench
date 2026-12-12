# Phase Field: plan（aim / system / design）

skill はこの md の該当節を読む。

## aim（design-aim）
QoI の選び方と主な検証（成長速度・組織サイズ・粗大化指数など）。

| QoI | 主な検証 | 注意 |
|---|---|---|
| 界面エネルギー（σ_num） | V2（Δx）, V6（tanh） | 設定値との一致が前提条件 |
| 成長速度・先端半径 | V2（Δx, W→0, Δt）, V4, V6（microsolvability） | 定常域、2D/3D |
| 粗大化指数・速度定数 | V3, V4, V6（LSW/粒成長則） | スケーリング域、粒子数 |
| 相分率・平衡組成 | V5（てこの原理） | 平衡到達の確認 |
| 組織の波長（λ, SDAS） | V2, V3, V4（周期境界の量子化） | 波長選択 |
| 固相率 fs(T)・偏析 | V5（Scheil/てこの帯）, V2 | 線形化範囲、拡散係数、冷却速度 |
| 一次/二次アーム間隔 | V2, V3, V4 | 2D/3D 差、領域幅 ≥ 数アーム |
- QoI が人工的な係数（W, L, 界面カイネティクス）に依存する場合、薄界面補正または W→0 外挿後の値を QoI とするかを aim で決める（`analyze.md`）。

## system（collect-properties / define-system）
物性・熱力学・動力学パラメータの一覧・単位・出典の種類は `references/type/properties.md`。collect-properties が `properties/<system>.csv` に集め、define-system が verified 行から採用値を選んで `system` を確定する。採用値は `system.property_refs`（{パラメータ: CSV の行 id}）でトレースし、仮定・調整したパラメータは `system.assumptions`（{パラメータ: 理由}）に理由を書く。

### system のキー
```yaml
system:
  description: ""
  model: {type: "", equations: [Allen-Cahn, Cahn-Hilliard], formulation: ""}  # KKS/WBM/多相場(Steinbach)/結晶塑性連成 など
  free_energy: {source: "", thermodynamic_database: "", database_hash: "", coupling: null, linearization_range: {}, approximation: null}  # coupling: tq | linearized | parabolic | double_well | other
  interface: {energy: null, anisotropy: {}, width: null, width_def: "", width_cells: null}  # width_def: tanh | 10-90 | slope など
  kinetics: {mobility: null, diffusion: {}, kinetic_coefficient: null, antitrapping: false}
  elasticity: null          # 弾性連成（固有ひずみ・弾性定数）
  nondimensionalization: {length: null, time: null, energy: null}
  code: {name: micress, version: "", executable: ""}   # name・version 必須（未確認は "unknown"）。micress | moose | prisms-pf | openphase | custom。version を必ず記録（下記）
  temperature_field: {mode: null, t_start: null, gradient: null, cooling_rate: null, file: null}  # isothermal|gradient|cooling_rate|external_file|coupled
  nucleation: {}            # MICRESS: 方式・核密度・過冷度分布・seed（params と同名キーは params 側が job 値）
  properties_required: true  # 物性値が不要な exp（収束試験など）は false + properties_waiver_reason（理由）。design-aim で確認
  properties_file: ""       # 物性値 CSV（properties/<system>.csv）
  property_refs: {}         # {パラメータ: properties CSV の行 id}
  assumptions: {}           # {パラメータ: 理由}
  sources: []
```

- schema は `references/type/schema.json`（`simwb.py validate` が検査）。`params` の典型キー: `dx, interface_width_cells, dt, cooling_rate, temperature_gradient, composition, nucleation_density, seed`。

### system の埋め方・注意
- **コードの version**: `system.code.version` に必ず記録（MICRESS は商用で version により .dri のキーワード・出力・数値界面幅と物理量の関係が変わり得る。MOOSE はコミット/リリース、自作は git hash）。version 依存の箇所は version を併記。**結果の比較は version が同じ exp 内でのみ行う**。バックエンド・version・ライセンス数・資源の上限は `environment.yaml` と `setup.md` から取り、この md に値を埋め込まない。
- **GPU 有無**: MICRESS・MOOSE は標準で CPU 前提。GPU の有無・種類で結果が変わる構成（GPU 対応コードの採用時）は同じ exp 内で統一する（要確認）。
- 熱力学 DB は version・ハッシュを `system.free_energy` に記録（パス+ハッシュで参照、コピーしない）。
- 定量 PF（Karma 型）は W·(モデル) の関係で界面カイネティクスを補正する。適用条件を system に書く。
- 線形化状態図を使う場合、exp の温度・組成が線形化範囲内であることを確認し記録（範囲外は結果が無意味）。

## design（design-conditions）
### MICRESS の exp 設計
| kind | vary | QoI | 判定 |
|---|---|---|---|
| convergence | 格子間隔 Δx（数値界面幅の格子点数は固定） | 先端速度・アーム間隔・固相率曲線 | 差 < tolerance |
| convergence | 数値界面幅（格子点数） | 先端半径・速度（薄界面補正の有無を併記） | 差 < tolerance |
| convergence | 時間刻み制御パラメータ（上限・係数） | QoI | 差 < tolerance。自動制御の履歴を記録 |
| convergence | 領域サイズ・2D/3D・seed 本数（核生成あり） | アーム間隔・粒径・fs | V3/V4 |
| calibration | 冷却速度・温度勾配を振った Scheil/てこ比較 | fs(T)、偏析比 | V5（`pf_scheil.py`） |
| comparison | 組成・冷却速度・温度勾配・核生成パラメータ | 組織指標 | 差 > U |
- 線形化状態図を使う場合、**exp の温度・組成が線形化範囲内**であることを design で確認し記録。

### 典型的な exp（vary の選び方）
| kind | vary | QoI | 判定 |
|---|---|---|---|
| convergence | Δx（界面幅固定、W/Δx = 3, 5, 8） | 成長速度・界面エネルギー | 差 < tolerance |
| convergence | 界面幅 W（W/Δx 固定） | 成長速度・先端半径 | 鋭い界面極限への外挿 |
| convergence | Δt（安定限界の 1/2, 1/4…） | QoI | 差 < tolerance |
| convergence | 領域サイズ・2D/3D | 組織サイズ・成長速度 | 差 < tolerance |
| calibration | 異方性強度・モビリティ | 実験/理論の成長則 | 参照誤差内 |
| calibration | PFHub ベンチマーク（`templates/type/pfhub_benchmark.md`） | 仕様の metric | 参照結果の範囲内 |
| calibration | 解析解（tanh・円の収縮・線形安定性） | σ_num、R(t)² の勾配、成長率 | 理論値との差 < tolerance |
| convergence | seed（n≥5） | 組織指標・粗大化指数 | SE < tolerance |
| comparison | 組成・冷却速度・温度勾配・弾性 | 組織指標 | 差 > U |

### verification.required の推奨
- 全 exp: V0, V1, V5
- convergence: + V2（Δx, Δt, W）、V4（領域）
- ノイズ・核生成・ランダム IC を含む: + V3（seed n≥5）
- 自作コード・新モデル・新しい自由エネルギー: + V6（解析解・ベンチマーク・MMS）
- 結果を exp の結論に使う本番 exp: + V7（コード version・seed・入力の記録）、V2/V4 は convergence exp への `depends_on`

### 設計上の注意
- 界面幅は物理界面（nm）より大きく取るのが普通 → 結果が W に依存しないこと（または薄界面補正の適用）を convergence exp で示す。
- 定量 PF（Karma 型）は W·(モデル) の関係で界面カイネティクスを補正する。適用条件を system に書く。
- PFHub（NIST）のベンチマーク問題で手順を確認してから本番。
- convergence は 1 軸ずつ: Δx（W, Δt 固定）→ Δt（Δx 固定）→ W（W/Δx 固定）の順。軸を同時に動かさない。
- Δx 水準は比 r ≥ 1.3（2 倍刻みが扱いやすい）。W/Δx を 3, 5, 8 のように振る場合は W 固定で Δx を変える。
- 計算コスト: Δx を半分にすると要素数が 2^d 倍（2D: 4、3D: 8）。陽解法はさらにステップ数が AC で 4 倍・CH で 16 倍（2D 総コスト: AC 16 倍、CH 64 倍）。水準数と walltime を見積もる。
- 計算前に決める: 乱数 seed の本数、終了時刻（スケーリング域に達する時間）、出力間隔（時系列 CSV は密、場は疎）。
- job 構成（DRY）: 基準 .dri（または .i）・線形化データは 1 つだけ持つ。job は `params` の差分だけを持ち、生成スクリプトで input を作る（雛形 `templates/type/micress/dri_checklist.md`、手順は `input.md`）。複数 exp で使う熱力学 DB・モビリティ DB はパス+ハッシュで参照（system.free_energy に記録、コピーしない）。
- 資源見積もり: 領域サイズ・格子数の上限、同時 job 数（ライセンス数）は `environment.yaml` から取る。

### hypothesis（`design.hypothesis`）
vary がどの QoI をどう動かすかの予想と根拠。analyze で照合する。
- 例（Δx）: 「Δx を細かくすると先端速度は漸近値に近づき、tolerance 以内に入る水準がある。根拠: 界面内格子点数が不足すると界面エネルギー・異方性の実効値がずれる」
- 例（冷却速度）: 「冷却速度を上げると二次アーム間隔は単調に減少する。根拠: 局所凝固時間の短縮（粗大化時間の減少）」
