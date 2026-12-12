# Phase Field: input

## 構成
コード・version・バックエンド・資源の上限は `environment.yaml` と `setup.md` から取る。version は `system.code.version` に記録し、version 依存の入力キー・既定は version を併記する。
- MICRESS: driving file `.dri`（下記「MICRESS」節）。MOOSE: `.i`（Mesh/Variables/ICs/Kernels/Materials/BCs/Executioner/Postprocessors/Outputs/Adaptivity）。PRISMS-PF: `parameters.prm` + `equations.cc`。自作コード: パラメータファイル + コードの version（git hash）。
- 雛形（プラグインルート基準）: `templates/type/micress/dri_checklist.md`（.dri の記録チェックリスト。基準 .dri は 1 つ）、 `templates/type/moose_allen_cahn.i`（円粒子の収縮・V6 用）、`templates/type/moose_cahn_hilliard.i`（スピノーダル分解・総組成保存）、`templates/type/pfhub_benchmark.md`（PFHub 実施手順）。どちらも Postprocessor で `total_F`・総組成・φ の min/max を CSV 出力（`scripts/pf_check.py` の既定列名）。
- MOOSE の Kernel/Material 名は MOOSE の version で変わる（version 依存）（例: `DerivativeParsedMaterial` の `function/args/f_name` → `expression/coupled_variables/property_name`）。雛形は新名称。使う version で `--check-input` を通して確認（要確認事項）。
- 物理パラメータ → 数値パラメータの換算結果（`pf_params.py` の出力）を `analysis/` か job の README に残す。

## 換算（二重井戸）
`F = ∫[f(φ) + κ/2·|∇φ|²]dV`。1D 平衡で κφ″ = f′ → (κ/2)φ′² = f。
| モデル | f | 平衡 | 平衡プロファイル | σ | 障壁高さ |
|---|---|---|---|---|---|
| dw01 | m φ²(1−φ)² | 0, 1 | φ=½(1+tanh(x/W)), W=2/a, a=√(2m/κ) | √(2κm)/6 = κa/6 | m/16 |
| dwpm | (m/4)(1−φ²)² | −1, 1 | φ=tanh(x/W), W=√(2κ/m) | (2√2/3)√(κm) = 2mW/3 | m/4 |
- 逆変換（dw01）: `κ = 6σ/a = 3σW`、`m = 3σa = 6σ/W`（W は tanh の W）。dwpm: `m = 3σ/(2W)`、`κ = 3σW/4`。
- 幅の定義（φ を [0,1] に正規化、dw01 の a で）: tanh の W = 2/a ／ 10–90 幅 = 2ln9/a = W·ln9 ≈ 2.197W ／ 最大勾配幅 1/max|φ′| = 4/a = 2W ／ 1–99 幅 = 2ln99/a ≈ 4.595W。**どの幅かを `system.interface.width` の備考に書く**（文献ごとに定義が違い、同じ「W」でも κ が数倍変わる）。
- 計算: `uv run python scripts/pf_params.py --sigma 0.5 --width 2e-9 --width-def 10-90 --dx 5e-10 --L 1 --M 1`（κ, m, 障壁高さ、各幅定義、W/Δx、Δt 上限を出力。`--kappa --m` で逆変換）。
- 動的係数: AC の界面モビリティ μ = Lκ/σ（V = μ·σ·H、H: 平均曲率和）→ `L = μσ/κ`。CH のモビリティと拡散: `M = D / f″(c_eq)`（f: 体積あたりエネルギー、c: その定義の組成。モル分率なら Vm の換算が必要）。
- 無次元化（長さ l0・時間 t0・エネルギー密度 e0）: `κ' = κ/(e0 l0²)`、`L' = L e0 t0`（AC）、`M' = M e0 t0/l0²`（CH）。基準量を `system.nondimensionalization` に書き、結果を物理単位へ戻す手順を analyze に残す。
- 薄界面（定量）モデル: W を物理値より大きく取る代償として界面カイネティクス（β）・反溶質トラッピングの補正係数を使う。係数と適用条件（W·V/D などの制約）を system に書く。

## 点検表（dry-check）
| 項目 | 確認 |
|---|---|
| 換算 | `pf_params.py` で再計算し input の κ, m, L, M と一致（桁・単位） |
| 構文 | MOOSE: `<app>-opt -i input.i --check-input`（実行せず入力検査） |
| 界面解像 | 幅内格子点数（`pf_params.py --dx`、定義を明記）。適応格子は最細レベルで |
| 安定条件 | 陽解法: `pf_params.py` の Δt 上限（AC: Δt ∝ Δx²、CH: Δt ∝ Δx⁴）に対し余裕 ≤ 0.5。陰/半陰解法でも精度のため Δt 感度を V2 で確認 |
| 自由エネルギー | DB の相・成分が対象系をカバー、温度範囲、放物近似の妥当範囲、TDB の hash |
| 初期条件 | 界面は平衡 tanh（幅は設定の W と整合）。核半径 > 臨界半径 R* = (d−1)σ/ΔG_v。組成の総量。ランダム IC の seed |
| 境界条件 | 周期/ゼロフラックス/固定、温度勾配・引き抜き速度。周期境界で領域が組織の数倍 |
| ノイズ | 振幅・適用領域・seed。熱ノイズは離散化で `⟨ξ²⟩ = 2k_BT·L/(Δx^d·Δt)`（Δx, Δt に依存 → V2 で振幅の扱いを確認） |
| 出力 | 全自由エネルギー・総組成・φ の min/max・相分率・界面位置の時系列 CSV。`checkpoint`（長時間計算）。場の出力間隔 |
| 再開 | `--recover` で再開可能な設定（checkpoint 出力）と、再開時に input を変えない運用 |
| job 間差分 | vary と seed 以外の差なし（`diff` で確認） |

## MICRESS（.dri）
**注意**: キーワード・節名・ファイル拡張子は MICRESS の version で異なり（version 依存）、ここでは確証のあるもののみ書く。**要確認**は実 .dri・マニュアルで埋める（`templates/type/micress/dri_checklist.md` の「.dri キーワード/節」欄）。

### 運用（DRY）
- 基準 .dri を 1 つ置き、vary の箇所だけを差し替えて job の .dri を生成する（生成スクリプト等。差し替え箇所は base.dri 内のコメントで明示）。job の `params`（dx, interface_width_cells, dt, cooling_rate, temperature_gradient, composition, nucleation 系, seed）が生成の入力。`diff base.dri jobs/<job>/*.dri` が vary と seed 以外でゼロ。
- 熱力学 DB・モビリティ DB・線形化データ・外部温度場（または上流 exp の成果物）を**パス+sha256 で参照**し、コピーしない。hash は `system.free_energy.database_hash` と .dri チェックリストに記録。

### 主要セクション（概念。キーワード・順序は要確認）
| 内容 | 決めること | 検証との関係 |
|---|---|---|
| 格子・領域 | 次元、格子点数、格子間隔 Δx、境界条件 | V2（Δx）, V4（領域・2D/3D） |
| 時間 | 終了条件、時間刻み（自動制御の上下限・係数）、出力間隔、restart 保存 | V1（時間刻み履歴）, V2 |
| 相 | 相の一覧・結晶構造・初期配置 | V5（相分率） |
| 成分 | 成分、初期組成（単位を明記）、拡散係数（温度依存） | V5（偏析・保存） |
| 熱力学データ連携 | 線形化状態図（ml, k 等）か Thermo-Calc TQ 経由の DB、線形化の基準温度・組成 | V1（範囲外・TQ 失敗）, V5（Scheil） |
| 相間相互作用 | 界面エネルギー、界面モビリティ（カイネティック係数）、異方性（種類・強度）、薄界面補正の有無 | V2（界面幅）, V6 |
| 核生成 | 方式、核密度・過冷度分布、seed、初期核サイズ | V3（seed）, 感度 |
| 温度場 | 一定 / 勾配+冷却速度 / 外部温度場の読込 | 下記「熱履歴からの組織予測」 |
| 出力 | 表形式出力（相分率・温度・時刻）、場、ログ詳細度 | V5, V1 |
- **数値界面幅は格子点数で指定**する（物理幅ではない）。物理界面エネルギー・モビリティとの関係は version・設定（薄界面補正の有無）で変わるため、採用値と根拠を記録し V2 で収束を確認する。点数の推奨値はマニュアルで確認（要確認。`V2.interface_cells_min` は経験則）。
- 線形化状態図: 温度・組成が**線形化の有効範囲に収まる**ことを input で確認（`pf_scheil.py` で TL・fs の計算に同じ ml, k を使い、DB の状態図計算と比較）。TQ 連携: DB の元素・相名が .dri と一致、Thermo-Calc ライセンス取得可。
- 核生成: 方式・分布の仕様を .dri から転記。実験の核密度・過冷度の出典を書く。

### 熱履歴からの組織予測（外部温度場を MICRESS に渡す場合の注意）
詳細は `references/lib/thermal-coupling.md`（熱履歴 → 組織予測の共通参照）。MICRESS 側の要点:
- **補間と格子比**: 熱解析（FLOW-3D 等）の格子は MICRESS の格子より桁で粗いのが普通。空間・時間補間の方式（線形等）と、熱格子/MICRESS 格子の比を記録し、補間で温度勾配・冷却速度がなまらないか（熱格子 1 セル内で G が一定とみなす）を確認。
- **熱力学データの整合**: 熱解析の物性（液相線・固相線・潜熱・比熱）と MICRESS の線形化状態図/TQ が食い違うと、凝固開始・終了温度が一致しない。両者の液相線・固相線・潜熱を並べて記録し、差を許容と比較（食い違うなら熱解析側か線形化を合わせる）。
- **過冷**: 熱モデルが平衡（液相線で凝固開始）を仮定していると、MICRESS の核生成過冷・成長過冷と二重/不整合になる。熱モデルが過冷を含むか、MICRESS 側で核生成過冷度をどう与えるかを明記。
- **凍結温度近似との使い分け**: 領域が小さく G・冷却速度が領域内で一定とみなせる（熱格子 1 セル程度、凝固範囲内で G・R がほぼ一定）なら、一定 G と冷却速度を与える簡易な方式で足りる。G・R が空間・時間で大きく変わる（溶融池・局所凝固速度が変わる）場合は外部温度場。適用条件を design で判断し記録。
- **領域切り出しと境界**: 熱解析全体のうち MICRESS で解く部分領域（位置・サイズ）と、その境界条件（周期/対称/ゼロフラックス）を記録。部分領域が代表性を持つか（凝固速度・G の変化範囲を含むか）。
- **液相流動なし**: MICRESS（拡散のみの設定）は対流を含まない。熱解析が流動を含む場合、溶質輸送・温度場の差が組織に影響する。影響が大きい系（溶融池・Marangoni 流れ）では適用範囲を限定して明記。
- **上流 exp の成果物**: 熱解析 exp の温度場ファイルは `design.depends_on`（exp id）＋パス＋sha256 で参照。単位・座標軸の向き・時間原点を記録。
