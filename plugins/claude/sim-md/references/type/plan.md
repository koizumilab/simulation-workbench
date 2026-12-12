# MD: plan（aim → system → design）

## aim（design-aim）
- QoI は平均量（密度・拡散係数・粘度・RDF・自由エネルギー・応力–ひずみ）。tolerance は統計誤差（SE）で決める（下の「典型的な exp」の判定）。
- kind: Δt・系サイズ・本計算長さ・カットオフの水準 → `convergence`、力場・MLIP vs 実験/DFT → `calibration`、温度・組成・ひずみ速度・構造 → `comparison`。
- 非平衡 MD（引張・せん断）はひずみ速度が実験より桁違いに速いことを aim に明記する。
- 結果は code の version・バックエンド・力場ファイルに依存し得るため、比較は同じ構成の exp 内で行う（下の「version 依存」）。

## system（collect-properties / define-system）
- 必要な物性値（力場の出典・適用範囲・参照密度・格子定数・融点・弾性など V6 の参照値）は `references/type/properties.md`、語彙は `schema.json` の `property_names`。`collect-properties` で `<workspace>/properties/<system>.csv` に集め、`define-system` が verified 行から採用値を選ぶ。`system.property_refs`（{パラメータ: CSV の行 id}）と `system.assumptions`（{パラメータ: 理由}）でトレースする。
- 実行環境（LAMMPS/GROMACS の version・バックエンド・精度・GPU・資源上限）は `environment.yaml` と `setup.md` から取る（本 md に値を書かない）。`system.code.version` に記録する。

### version 依存（結果を変え得る点）
結果の比較は `system.code.version`・バックエンド・精度が同じ exp 内でのみ行う。次は version 依存なので、使う version を併記して確認する。
- **LAMMPS**: コマンド・style 名・キーワード（`fix`・`pair_style`・`kspace_modify`・thermo の `econserve` など）、パッケージの有無、`units` ごとの既定値は version で変わり得る（要確認: 使用 version のマニュアル）。ログの文言（`Loop time`・`Lost atoms` など。`md_check.py`/`md_extract.py` が拾う）や thermo 列名も version 依存。
- **GROMACS**: `.mdp` のキー名・既定値（`verlet-buffer-tolerance`、`cutoff-scheme`、熱浴/圧力浴の名前）、出力ファイル名・`gmx energy` の項目名は version で変わり得る。`-DGMX_DOUBLE`（精度）はビルドで決まる。
- **力場ファイル**: 同名でも version で係数が異なる場合がある。`system.forcefield.version` と sha256 で固定する。
- **GPU / バックエンド**: LAMMPS の GPU / KOKKOS パッケージ（`-sf gpu` / `-sf kk`）と CPU は、混合精度・演算順・近接リストの扱いが異なり、軌跡は同一初期条件でも分岐する。GROMACS も GPU 計算（`-nb gpu` 等）と CPU で軌跡が変わる。分岐は統計量（平均・SE）では許容されるが、短い run のエネルギー・NVE ドリフト・数値の再現（V7）は精度（mixed/double）とバックエンドで変わる。比較する job は同じバックエンド・精度に固定し（`environment.yaml`）、差が SE に近いときは別バックエンドで再確認する。

### system のキー
```yaml
system:
  description: ""
  composition: {molecules: {}, natoms: null}
  forcefield: {name: "", version: "", files: [], source: ""}   # OPLS-AA/AMBER/CHARMM/EAM/Tersoff/ReaxFF/MLIP
  water_model: null      # TIP3P/TIP4P/2005/SPC/E
  electrostatics: {method: PPPM, cutoff: 1.2, accuracy: 1.0e-5}  # nm or Å を明記
  vdw: {cutoff: null, tail_correction: true}
  constraints: null      # SHAKE/LINCS
  ensemble: NPT          # 本計算のアンサンブル: NVE|NVT|NPT|NPH
  code: {name: LAMMPS, version: ""}   # name・version 必須（未確認は "unknown"）。version・バックエンド・精度は environment.yaml から
  properties_required: true  # 物性値が不要な exp（収束試験など）は false + properties_waiver_reason（理由）。design-aim で確認
  properties_file: ""        # 物性値 CSV（<workspace>/properties/<system>.csv）
  property_refs: {}          # {パラメータ: CSV の行 id}
  assumptions: {}            # {パラメータ: 理由}
  sources: []
```
`schema.json` で検査: `forcefield.name`・`code.name` は必須、`ensemble` は enum、数値は非負。

### ポテンシャルの選定
- 出典と version を `system.forcefield`（name, version, source, files）と `system.sources`（ファイルのパス + sha256。複数 exp で使う力場ファイルはコピーしない）に記録。入手元の例: NIST IPR、OpenKIM、論文の SI。
- **適用範囲**: フィット対象の物性・温度圧力範囲・相を出典で確認し、`system.forcefield.valid_range: {temperature: [min, max] (K), pressure: [min, max] (bar)}` に書く。design の条件が範囲外なら（`md.potential.valid_range`）理由か別ポテンシャルを検討。
- **転移性**: 目的の QoI に近い最小ベンチマーク（格子定数・凝集エネルギー・弾性定数・空孔形成エネルギー・融点・密度・RDF）を参照値と比較する計画を design に入れる（check.md V6）。
- **短距離反発**: 照射・高エネルギー衝突・高圧では ZBL 等の接続の有無を確認（接続なしのポテンシャルは近距離で非物理的に柔らかい場合がある）。
- **MLIP**: 学習データの範囲（組成・構造・T/P）、テスト誤差（エネルギー meV/atom・力 meV/Å）、外挿指標（不確かさ・extrapolation grade）の取得方法を確認。
- **電荷モデル**: 固定電荷 / QEq / 分極の別を記録。固定電荷は系が電気的に中性であること。
- 機械的な点検は `guardrails.json`（`md.potential.*`）。

### 元素・分子の組合せで変わる条件
| 条件 | 注意 | 点検 |
|---|---|---|
| 多元系 EAM/MEAM | 全元素対を含む合金ファイル（setfl/fs）が必要。ファイルのヘッダ元素リストと `pair_coeff * * file El…` の対応、data の質量の一致。純金属ポテンシャルを幾何平均で混ぜない | `md.potential.element_map`（`md_ffcheck.py`） |
| Tersoff / SW | 使う元素の全 3 体組合せ（順序付き）のパラメータが必要 | 同上 |
| ReaxFF | パラメータセットが対象元素を含むこと。セットの想定系（水系・燃焼・酸化物など）と目的の系が合うかは出典で確認 | 元素の包含は同上。適用性は要確認（出典） |
| 混合則 | LJ 異種対は力場ごとに規定（Lorentz–Berthelot=算術 / 幾何平均）。力場の文書に従い `pair_modify mix` か明示 `pair_coeff` を設定 | `md.mixing.rule`（manual）。`pair_coeff` の網羅は `md.potential.pair_coverage` |
| 異なる出典の混在 | 溶質・水・イオンの力場体系が違うと整合しない（例: 水モデルと力場の組合せ）。混ぜるなら根拠を記録 | `md.potential.mixed_sources`（manual） |
| H を含む | 拘束なし 0.5–1 fs、H 結合拘束で 2 fs。水素質量再配分でさらに大きい Δt は可能な場合があるが要確認 | `md.constraint.hydrogen_dt` |
| イオン・極性系 | PPPM/PME の精度、非中性系の背景電荷の影響、固定電荷/QEq の別 | `md.charge.neutral`、`md.electrostatics.ionic`（manual） |
| 金属–有機・酸化物–水など異種界面 | 異種結合の相互作用は別出典になりがち。界面・吸着エネルギーを参照値と照合 | `md.interface.heterogeneous`（manual） |
| 軽元素（H・Li など）の低温物性 | 核の量子効果が無視できない場合がある（古典 MD の適用範囲を確認。要確認） | design で明記 |

## design（design-conditions）
- **vary の選び方**: 1 exp の vary は 1 つの数値パラメータ（convergence）か 1 つの物理条件（comparison）。それ以外（力場・アンサンブル・Δt・カットオフ・系サイズ・本計算長さ）は fixed。job 間の差は params（と seed）のみ。
- **hypothesis（`design.hypothesis`）**: vary がどの QoI をどう動かすかの予想と根拠。例:
  - 「Δt を 1→2 fs にすると、NVE エネルギードリフトは増えるが、密度の平均は SE 内で変わらない（H 拘束あり。拘束なしなら Δt 2 fs は不可）」。
  - 「温度を 300→400 K にすると、拡散係数は Arrhenius 則に従い約 N 倍になる（出典の活性化エネルギー。力場の適用範囲内）」。
- 必要な検証・job 構成・資源見積もりは下記。

### params のキー（job.yaml・vary の 1 水準分）
| キー | 単位 | 備考 |
|---|---|---|
| `temperature` | K | |
| `pressure` | bar（コードの単位系に合わせ README に明記） | NVT/NVE では省略 |
| `timestep` | fs | |
| `natoms` / `box` | 個 / 箱長 3 成分（nm か Å を system に明記） | 系サイズ掃引 |
| `cutoff` | nm か Å | |
| `seed` | 整数 | 速度初期化・熱浴 |
| `run_length` | ns | production の長さ |

### 典型的な exp
| kind | vary | QoI | 判定 |
|---|---|---|---|
| convergence | Δt（0.5, 1, 2 fs） | NVE エネルギードリフト、QoI | ドリフト < 許容、QoI 差 < SE |
| convergence | 系サイズ N | 拡散係数・粘度・界面張力 | 1/L 外挿 |
| convergence | 本計算長さ | QoI の SE | SE < tolerance |
| convergence | カットオフ | 密度・エネルギー | 差 < SE |
| calibration | 力場パラメータ・MLIP | 密度・蒸発熱・RDF・弾性定数 vs 実験/DFT | 参照誤差内 |
| comparison | 温度・組成・ひずみ速度・構造 | 平均量 | 差 > 2√(SE_a²+SE_b²) |

### verification.required の推奨
- 全 exp: V0, V1, V3, V5
- convergence（Δt/N）: + V2 / V4
- calibration: + V6
- 非平衡 MD（せん断・引張）: + ひずみ速度依存の確認（設計に含める）

### 長さ・試行数の見積り
- 先に短い試行（予備 run）で自己相関時間 τ を測り、必要長 ≈ 2τ × N_eff（目標 ≥ 50 だが SE 目標から逆算）+ 平衡化。
- 拡散係数: MSD が拡散域（log-log 傾き 1）に十分な長さ入る時間を確保（弾道域・ケージ域の後）。
- 系サイズ: 粘度・拡散は有限サイズ補正（Yeh–Hummer）を使うなら 3 サイズ以上で検証。

### 設計上の注意
- 条件の差は params のみ。複数 exp の力場はパス + sha256 で参照。job ディレクトリは params と seed の差分だけを持つ。
- 独立試行 n ≥ 3（推奨 5）。seed は速度初期化と熱浴の両方。
- 平衡化時間の見積: 緩和時間（回転相関・拡散で粒子間距離を移動する時間）の数倍以上。
- 非平衡（引張・せん断）はひずみ速度が実験より桁違いに速いことを aim に明記し、速度依存を vary に入れるか判断。
- 熱浴/圧力浴: 平衡化は Berendsen 可、本計算は Nosé–Hoover / Langevin / Bussi(v-rescale) と MTK/Parrinello–Rahman/C-rescale（Berendsen は揺らぎが誤り）。
