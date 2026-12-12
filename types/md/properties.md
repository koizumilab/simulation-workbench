# MD: properties — 必要な物性値

MD の exp 設計で必要な、力場・系の情報と検証用の参照物性。参照値は V6（実験/文献との比較）に使う。`system.forcefield` / `composition` のキーと対応。

| property_name | 標準単位 | 何に使うか | 温度・組成依存 | 主な出典の種類 | 必須/任意 |
|---|---|---|---|---|---|
| forcefield_source | — | `forcefield.source`。力場の出典（論文・version・ファイル） | — | 原論文・NIST IPR・OpenKIM | 必須 |
| forcefield_valid_range | — | `forcefield.valid_range`。適用 T・P・相・組成 | — | 原論文 | 必須 |
| atomic_mass | kg（慣用 g/mol・u） | 質量設定・密度換算 | 同位体組成 | IUPAC | 必須 |
| lattice_constant | m | 初期構造・V6 の格子定数比較 | T 依存（熱膨張） | 実験（XRD）・文献 | 必須 |
| reference_density | kg/m^3 | V6 の密度比較・初期ボックスサイズ | T・P 依存 | 実験・文献 | 必須 |
| melting_temperature | K | V6・相の選択（固液判定） | P 依存 | 実験・文献 | 必須 |
| cohesive_energy | J/atom | 力場の再現性確認 | — | 実験・DFT | 任意 |
| bulk_modulus | Pa | V6 の弾性比較 | T 依存 | 実験・文献 | 任意 |
| elastic_constants | Pa（C11, C12, C44 等） | V6 | T 依存 | 実験・文献 | 任意 |
| thermal_expansion_coefficient | 1/K | V6・NPT の妥当性 | T 依存 | 実験 | 任意 |
| diffusion_coefficient | m^2/s | V6（検証用の参照値） | T 依存（Arrhenius） | 実験・文献 | 任意 |
| viscosity | Pa s | V6（液体の場合） | T 依存 | 実験・文献 | 任意 |
| surface_tension | N/m | V6（液体・界面の場合） | T 依存 | 実験・文献 | 任意 |
| heat_of_vaporization | J/mol | V6（分子液体の場合） | T 依存 | 実験・NIST | 任意 |
| rdf_peak_position | m | V6（RDF の第一ピーク位置） | T 依存 | 回折実験・文献 | 任意 |
| partial_charge | C（慣用 e） | 静電相互作用の電荷（電荷付き力場のみ） | 力場固有 | 力場の原論文 | 任意 |

## 調べ方の注意
- 力場は適用範囲外（T、P、相、欠陥・界面）で使わない。力場の原論文が再現した物性（格子定数・弾性・融点）を参照値と照合してから採用。
- 融点は力場ごとに実験値から大きくずれる。実験値と力場固有の計算値（原論文）を混同しない。value に実験値か力場値かを method 列で区別。
- 密度・格子定数は温度・圧力条件を T_range に明記（0 K 外挿か室温か）。拡散係数・粘度は有限サイズ補正の有無（YH 補正など）と測定法を note に。
- 単位: 原子量は g/mol（u）、エネルギーは eV/atom 表記が多い。SI（kg, J）への換算を value に、元表記は note に。
- 参照値は力場の fitting に使われたデータと独立か確認（循環検証を避ける）。
- 採用時にユーザーへ確認: 力場の選択理由と適用範囲、検証に使う物性と判定許容差（`references/type/check.md`）。

## 語彙外の物性を見つけたとき
- snake_case・単位を名前に含めない・既存名と重複しない。追加時は本表と schema.json `property_names` を同期。

## 参照
- `references/type/plan.md`（system のキー・ポテンシャルの選定）
- `references/type/input.md`（LAMMPS 構成・点検表）
- `references/type/check.md`（検証手法 V6）
