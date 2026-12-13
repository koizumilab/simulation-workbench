# CFD: properties — 必要な物性値

Flow-3D 熱流体（溶融池・凝固）の exp 設計で必要な物性。`system.fluid` / `heat_source` / `physics` のキーと対応。温度依存は表（T テーブル）で収集し、CSV の `T_range` に範囲を書く。

| property_name | 標準単位 | 何に使うか | 温度・組成依存 | 主な出典の種類 | 必須/任意 |
|---|---|---|---|---|---|
| density_liquid | kg/m^3 | `fluid.rho`。浮力・質量保存 | T 依存（液相） | 文献・JMatPro・測定 | 必須 |
| density_solid | kg/m^3 | 凝固収縮・固相の扱い | T 依存 | 同上 | 任意 |
| viscosity | Pa s | `fluid.mu`。Re・流動 | T 依存（Arrhenius 型が多い） | 文献・測定 | 必須 |
| surface_tension | N/m | 自由表面・Marangoni の基準値 | T・組成（S, O 等の表面活性元素）依存 | 文献・測定 | 必須 |
| surface_tension_temperature_coefficient | N/(m K) | `fluid.dsigma_dT`。Marangoni 流れの向きと強さ | 符号が表面活性元素で反転 | 文献 | 必須 |
| thermal_conductivity | W/(m K) | `fluid.k`。温度場・溶融池形状 | T 依存（固相/液相で別） | 文献・JMatPro | 必須 |
| specific_heat | J/(kg K) | `fluid.cp`。熱容量 | T 依存 | 文献・DSC | 必須 |
| latent_heat_fusion | J/kg | `fluid.latent_heat`。凝固・融解のエネルギー収支 | 弱い組成依存 | 文献・DSC | 必須 |
| solidus_temperature | K | `fluid.solidus`。相変化範囲 | 組成依存 | 状態図・DSC | 必須 |
| liquidus_temperature | K | `fluid.liquidus` | 組成依存 | 同上 | 必須 |
| boiling_temperature | K | `fluid.boiling_point`。蒸発・反跳圧 | 圧力依存 | 文献 | 任意 |
| thermal_expansion_coefficient | 1/K | `fluid.beta`。自然対流 | T 依存 | 文献 | 任意 |
| emissivity | 無次元 | 放射損失（`physics.radiation`） | T・表面状態依存 | 文献・測定 | 任意 |
| absorptivity | 無次元 | `heat_source.absorptivity`。入熱の実効値 | 波長・表面状態・キーホール化で変化 | 文献・測定・校正 | 必須 |
| vapor_pressure_coefficients | 要確認 | 蒸発・反跳圧モデル（`physics.evaporation`） | T 依存 | 文献 | 任意 |
| convective_heat_transfer_coefficient | W/(m^2 K) | 境界の対流冷却（雰囲気ガス） | 条件依存 | 文献・設定値 | 任意 |
| reference_melt_pool_depth | m | V6: 実験の溶融池深さ（比較対象） | 条件（P, v）依存 | 論文・断面観察 | 任意 |
| reference_melt_pool_width | m | V6: 実験の溶融池幅 | 同上 | 同上 | 任意 |

## 調べ方の注意
- 溶融池の温度は液相線を大きく超えるため、液相域の T 依存値（μ, σ, k）の外挿範囲を T_range に明記。固相データを液相に流用しない。
- surface_tension は表面活性元素（S, O）の含有量で値も dσ/dT の符号も変わる。組成（ppm 単位）を composition 列に記録し、合金ロットとの対応を確認。
- 単位: 粘度は mPa s 表記が多い（Pa s に換算）。比熱は J/(g K) と J/(kg K) の取り違えに注意。
- 液相線/固相線は平衡か非平衡（Scheil）か、組成範囲を記録。Flow-3D 側の相変化の定義（固相率の扱い）との整合は要確認。
- absorptivity は材料物性ではなく装置・条件依存の有効値。文献値を使う場合は波長・粉末/バルク・走査条件を note に書き、校正（溶融池寸法との照合）が必要かをユーザーに確認。
- 粉末床の場合の有効熱伝導率・有効密度の扱いは要確認。
- 採用時にユーザーへ確認: 合金組成、液相域の T 依存モデルの採用元、absorptivity の根拠。

## 語彙外の物性を見つけたとき
- snake_case・単位を名前に含めない・既存名と重複しない。追加時は本表と schema.json `property_names` を同期。

## 参照
- `references/type/plan.md`（system のキー・熱流体の設計上の注意）
- `references/type/input.md`（Flow-3D の input 構成）
- `references/type/check.md`（物理整合・検証）
