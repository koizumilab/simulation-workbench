# DFT: properties — 必要な物性値

DFT の exp 設計では、計算入力ではなく検証用の参照物性（実験値・他計算値）と擬ポテンシャルの出典が中心。`system.structure` / `pseudopotential` / `functional` のキーと対応。

| property_name | 標準単位 | 何に使うか | 温度・組成依存 | 主な出典の種類 | 必須/任意 |
|---|---|---|---|---|---|
| experimental_lattice_constant | m（慣用 Å） | V6: 格子定数の比較。初期構造 | T 依存（測定温度を記録） | 実験（XRD）・ICSD・Materials Project | 必須 |
| experimental_bulk_modulus | Pa | V6: 体積弾性率の比較 | T 依存 | 実験・文献 | 必須 |
| experimental_elastic_constants | Pa | V6（C11, C12, C44 等） | T 依存 | 実験・文献 | 任意 |
| formation_energy_reference | J/mol（慣用 eV/atom） | V6: 形成エネルギーの比較 | 参照状態依存 | 熱化学データ・OQMD・Materials Project | 必須 |
| cohesive_energy_reference | J/atom（慣用 eV/atom） | V6 | — | 実験 | 任意 |
| band_gap_reference | J（慣用 eV） | V6: バンドギャップの比較（汎関数の過小評価に注意） | T 依存 | 実験（光学/輸送）・GW 文献 | 任意 |
| magnetic_moment_reference | A m^2（慣用 μB） | V6: 磁気モーメントの比較 | T・秩序依存 | 実験（中性子）・文献 | 任意 |
| work_function_reference | J（慣用 eV） | V6: 仕事関数（面指数依存） | 面・表面状態依存 | 実験・文献 | 任意 |
| surface_energy_reference | J/m^2 | V6: 表面エネルギー | 面指数依存 | 文献・実験（外挿） | 任意 |
| space_group | — | 構造の同定・対称性判定 | 相依存 | ICSD・原論文 | 必須 |
| structure_source | — | `structure.source`。構造の出典（ID・文献） | — | ICSD・COD・Materials Project | 必須 |
| pseudopotential_source | — | `pseudopotential.set`。PP の出典・version・汎関数 | — | PP ライブラリ（SSSP, PSlibrary, PAW 等） | 必須 |
| pseudopotential_valence | — | `pseudopotential.valence`。価電子配置 | — | PP ライブラリ | 必須 |
| hubbard_u_value | J（慣用 eV） | `hubbard_u`。系に対する U の出典 | 系・PP 依存 | 文献（線形応答等） | 任意 |
| reference_functional_benchmark | — | `functional`。比較対象に使う汎関数・コードの文献値 | 汎関数依存 | Delta ベンチマーク・文献 | 任意 |

## 調べ方の注意
- 実験格子定数は測定温度を記録（DFT は 0 K 付近、ゼロ点運動・熱膨張補正の有無で数 % の差になりうる。補正の要否は要確認）。比較は同じ相・磁気状態・スピン配置で行う。
- 形成エネルギーは参照状態（元素の標準状態、PP・汎関数・U の補正スキーム）に依存する。計算と同じ参照状態・補正かを確認し、文献値の補正（Materials Project の補正など）を note に。
- バンドギャップは LDA/GGA で過小評価されるのが既知で、参照値は実験/GW を区別。直接比較せず傾向（定性）比較にするかユーザーに確認。
- 単位: eV・Å 表記が慣用。value は SI に換算し、元値・元単位を note に残す（換算係数は CODATA 値を使う。丸め差は要確認）。
- PP の出典: ライブラリ名・version・汎関数・価電子配置を記録。異なる汎関数の PP の混在は不可。
- 採用時にユーザーへ確認: 比較する相と磁気状態、補正スキーム、判定許容差（`references/type/check.md`）。

## 語彙外の物性を見つけたとき
- snake_case・単位を名前に含めない・既存名と重複しない。参照値は `<物性>_reference` 形式に揃える。追加時は本表と schema.json `property_names` を同期。

## 参照
- `references/type/plan.md`（system のキー・PP の選定）
- `references/type/input.md`（点検表）
- `references/type/check.md`（検証手法 V6）
