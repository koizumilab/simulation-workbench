# Phase Field: properties — 必要な物性値

MICRESS（多相・多成分）の exp 設計で必要な物性・熱力学・動力学パラメータ。`system.free_energy` / `interface` / `kinetics` / `temperature_field` / `nucleation` のキーと対応。

| property_name | 標準単位 | 何に使うか | 温度・組成依存 | 主な出典の種類 | 必須/任意 |
|---|---|---|---|---|---|
| liquidus_temperature | K | `free_energy.liquidus`・線形化（`lin_tm`） | 組成依存 | 状態図・CALPHAD | 必須 |
| solidus_temperature | K | `free_energy.solidus` | 組成依存 | 同上 | 必須 |
| eutectic_temperature | K | `lin_te`・共晶系の設定 | 組成固定 | 状態図 | 任意 |
| liquidus_slope | K/(mass fraction) | `lin_ml`。線形化した状態図 | 組成・T 依存 | CALPHAD・状態図 | 必須 |
| partition_coefficient | 無次元 | `lin_k`・`model.partition_coefficients` | 組成・T 依存 | CALPHAD・状態図 | 必須 |
| interface_energy | J/m^2 | `interface.energy`。界面幅・駆動力のスケール | 方位・T 依存 | 文献（MD・実験）・推定 | 必須 |
| interface_energy_anisotropy | 無次元 | `interface.anisotropy`・`anisotropy_strength`。デンドライト形状 | 対称性（4 回/6 回）依存 | 文献 | 必須 |
| gibbs_thomson_coefficient | K m | 界面エネルギーとの整合・先端半径 | 組成依存 | 文献・導出 | 任意 |
| interface_mobility | m^4/(J s) | `kinetics.mobility`（定義は version で要確認） | T 依存（活性化型） | 文献・推定 | 必須 |
| kinetic_coefficient | m/(s K) | `kinetics.kinetic_coefficient` | T 依存 | 文献・MD | 任意 |
| diffusion_coefficient_liquid | m^2/s | `kinetics.diffusion`。成分ごと | T 依存（Arrhenius） | 文献・熱力学/モビリティ DB | 必須 |
| diffusion_coefficient_solid | m^2/s | 同上（固相拡散・逆拡散） | T 依存 | 同上 | 必須 |
| diffusion_prefactor | m^2/s | Arrhenius の D0（上記の元データ） | — | 同上 | 任意 |
| diffusion_activation_energy | J/mol | Arrhenius の Q | — | 同上 | 任意 |
| latent_heat | J/m^3 | 温度場結合時の発熱・駆動力 | T 依存 | CALPHAD・文献 | 任意 |
| thermodynamic_database_source | — | `free_energy.thermodynamic_database`。DB 名・version・ハッシュ | — | TDB・ベンダー資料 | 必須 |
| nucleation_undercooling | K | `nucleation_undercooling`。核生成条件 | 有効値 | 実験・文献・キャリブレーション | 任意 |
| nucleation_density | m^-3 | `nucleation_density` | 有効値 | 同上 | 任意 |
| initial_composition | mass fraction | `composition`・`free_energy.c0` | — | 合金規格・分析値 | 必須 |
| molar_volume | m^3/mol | 組成単位換算（mol ↔ 質量分率） | 組成・T 依存 | 文献・CALPHAD | 任意 |

## 調べ方の注意
- 液相線勾配・分配係数は線形化の範囲（`linearization_range`）で決まる。平衡/非平衡、組成、T 範囲を記録し、MICRESS 側の線形化と別の DB 由来値を混ぜない。
- 界面エネルギー・モビリティは文献間のばらつきが大きく、定義（モビリティの次元・基準、界面エネルギーの方位平均か）が出典で異なる。MICRESS 内部の定義との対応は要確認。
- 拡散係数: 成分ごと・相ごと・T 範囲を明記。単位は m^2/s（cm^2/s 表記が多い）。D0 と Q から計算する場合は T_range 外へ外挿しない。
- 組成: mass% / mol% / mass fraction の取り違えに注意。value は SI（質量分率は無次元）で保存し、元表記を note に残す。
- 熱力学データベースはversion・ハッシュを記録（`free_energy.database_hash`）。再現のため出典 DB 名と version が不明な値は採用しない。
- 採用時にユーザーへ確認: 合金系と成分、熱力学 DB の採用元、界面エネルギー・モビリティの出典と定義、非平衡（トラッピング）の扱い。

## 語彙外の物性を見つけたとき
- snake_case・単位を名前に含めない・既存名と重複しない。成分・相ごとの値は composition 列・note に記載（名前に成分名を入れない）。追加時は本表と schema.json `property_names` を同期。

## 参照
- `references/type/plan.md`（system のキー・MICRESS の exp 設計）
- `references/type/input.md`（換算・MICRESS のセクション）
- `references/type/check.md`（物理整合・検証）
