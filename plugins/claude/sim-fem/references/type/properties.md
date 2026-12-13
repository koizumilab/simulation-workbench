# FEM: properties — 必要な物性値

FEM の exp 設計で必要な材料物性（構成則別）。`system.materials` / `contact` のキーと対応。

| property_name | 標準単位 | 何に使うか | 温度・組成依存 | 主な出典の種類 | 必須/任意 |
|---|---|---|---|---|---|
| density | kg/m^3 | 質量・慣性（動解析・固有振動・自重） | 弱い T 依存 | データシート・文献 | 必須 |
| youngs_modulus | Pa | 弾性（全構成則）。`initial_stiffness`・変位 | T 依存 | データシート・引張試験 | 必須 |
| poisson_ratio | 無次元 | 弾性 | 弱い T 依存 | 同上 | 必須 |
| yield_stress | Pa | 弾塑性の降伏。`peak_load` | T・ひずみ速度依存 | 引張試験・規格 | 必須 |
| hardening_modulus | Pa | 線形等方硬化の係数 | T 依存 | 引張試験 | 任意 |
| hardening_exponent | 無次元 | べき乗則硬化（K, n の n） | T 依存 | 引張試験 | 任意 |
| strength_coefficient | Pa | べき乗則硬化の K（Hollomon 等） | T 依存 | 引張試験 | 任意 |
| ultimate_tensile_strength | Pa | 破断・最大荷重の検証 | T 依存 | 引張試験・規格 | 任意 |
| true_stress_strain_curve | Pa（応力-ひずみ表） | 表形式の硬化則入力 | T・速度依存 | 引張試験 | 任意 |
| thermal_expansion_coefficient | 1/K | 熱応力・熱-機械連成 | T 依存 | データシート | 任意 |
| thermal_conductivity | W/(m K) | 熱伝導解析 | T 依存 | 同上 | 任意 |
| specific_heat | J/(kg K) | 熱伝導（非定常） | T 依存 | 同上 | 任意 |
| friction_coefficient | 無次元 | `contact.friction`。接触摩擦 | 表面・潤滑依存 | 試験・文献 | 任意 |
| fracture_toughness | Pa m^0.5 | 破壊力学（き裂を扱う場合のみ） | T 依存 | 試験・規格 | 任意 |
| damping_ratio | 無次元 | 動解析の減衰（Rayleigh 係数の元） | 系依存 | 試験・設計基準 | 任意 |
| reference_max_displacement | m | V6: 実験/解析解の比較（`qoi: max_displacement`） | 荷重依存 | 実験・理論解 | 任意 |

## 調べ方の注意
- 硬化則は真応力-真ひずみで入力するソルバーが多い（公称値との取り違えに注意）。出典の応力が公称か真かを note に書く。
- 降伏応力は 0.2% 耐力か上降伏点か、規格値（最小保証）か実測値かを区別。硬化則のパラメータはひずみ範囲に依存し、範囲外へ外挿しない。
- 単位: MPa・GPa 表記を Pa に換算。ソルバーの単位系（mm-t-s 等）は `geometry.units`・`references/type/input.md` と整合（SI への換算は value、解析単位系は note）。
- 異方性・温度依存・ひずみ速度依存は、ソルバーが対応する構成則かを確認（対応する構成則名は要確認）。
- 採用時にユーザーへ確認: 材料の規格・熱処理状態、構成則（弾性/弾塑性/硬化則の種類）、公称/真応力の別。

## 語彙外の物性を見つけたとき
- snake_case・単位を名前に含めない・既存名と重複しない。追加時は本表と schema.json `property_names` を同期。

## 参照
- `references/type/plan.md`（system のキー・QoI 設計）
- `references/type/input.md`（構成・雛形・点検表）
- `references/type/check.md`（検証手法）
