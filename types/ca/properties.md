# CA: properties — 必要な物性値

ExaCA の exp 設計で必要な物性・パラメータと調べ方。温度履歴そのもの（Flow-3D 等の出力）は本表の対象外（`references/type/input.md`「温度データ形式」）。`system.material` / `nucleation` / `substrate` のキーと対応。

| property_name | 標準単位 | 何に使うか | 温度・組成依存 | 主な出典の種類 | 必須/任意 |
|---|---|---|---|---|---|
| liquidus_temperature | K | `material.liquidus`。温度データの tl 判定・凝固開始 | 組成依存（平衡/非平衡で別値） | 状態図・CALPHAD・DSC・合金規格 | 必須 |
| solidus_temperature | K | `material.solidus`。凝固終了・凝固範囲 | 組成依存 | 同上 | 必須 |
| freezing_range | K | `material.freezing_range`（liquidus − solidus。導出値） | 組成依存 | 上 2 値から算出 | 任意 |
| interface_response_coefficients | m/s（V(ΔT) の係数列。次数・ΔT 単位は要確認） | `material.interface_response`。成長速度・CFL（`check.md` V1） | ΔT 依存（多項式）。組成依存 | LGK/KGT 等のモデル計算・CALPHAD 由来の fit | 必須 |
| interface_response_valid_range | K | 上記 V(ΔT) の適用 ΔT 範囲（外挿の判定） | — | 同上 | 必須 |
| nucleation_density | m^-3 | `nucleation.density`。CET・等軸晶分率 | 冷却条件で変わる有効値 | EBSD からのキャリブレーション・文献 | 必須 |
| nucleation_mean_undercooling | K | `nucleation.mean_undercooling` | 有効値 | 同上 | 必須 |
| nucleation_stdev_undercooling | K | `nucleation.stdev_undercooling` | 有効値 | 同上 | 必須 |
| substrate_mean_grain_size | m | `substrate.mean_grain_size`。エピタキシャル成長の初期組織 | — | EBSD・金属組織観察 | 必須 |
| substrate_texture_index | 無次元 | 基板方位の集合組織（`substrate.orientation_file` の妥当性確認） | — | EBSD | 任意 |
| density | kg/m^3 | 温度場の入力（熱計算側）との整合確認 | T 依存 | 文献・データシート | 任意 |
| thermal_conductivity | W/(m K) | 温度場の整合確認・G の見積り | T 依存 | 文献・JMatPro 等 | 任意 |
| specific_heat | J/(kg K) | 同上（冷却速度の見積り） | T 依存 | 同上 | 任意 |
| latent_heat | J/kg | 温度場側との整合（Flow-3D 側の設定と一致させる） | — | 文献・DSC | 任意 |
| partition_coefficient | 無次元 | V(ΔT) 計算の入力・偏析の見積り | 組成・T 依存 | 状態図・CALPHAD | 任意 |
| liquidus_slope | K/(mass fraction) | 同上（成分過冷） | 組成依存 | 状態図・CALPHAD | 任意 |
| ebsd_reference_grain_size | m | V6: 実験の平均粒径（比較対象） | 試料・位置に依存 | 論文・自前 EBSD | 任意 |
| ebsd_reference_aspect_ratio | 無次元 | V6: 実験の粒のアスペクト比 | 同上 | 同上 | 任意 |
| ebsd_reference_texture_index | 無次元 | V6: 実験の集合組織指標 | 同上 | 同上 | 任意 |

## 調べ方の注意
- 液相線/固相線: 平衡か非平衡（Scheil）か、組成（合金の公称組成か規格範囲か）、測定法（DSC の加熱/冷却、昇温速度）を必ず記録。文献間で数十 K 違いうる（具体幅は要確認）。ExaCA が参照する温度が平衡値か非平衡値かの扱いは要確認。
- V(ΔT) 係数: 多項式の次数・ΔT の単位（K）・V の単位（m/s か μm/s か）・適用範囲を出典ごとに確認。範囲外の外挿は不可。合金種ごとの係数は出典の有無を先に確認し、無ければ「要確認」とする。
- 核生成パラメータは物性ではなく有効値（キャリブレーション結果）。文献値は冷却条件・合金が違えば流用不可。calibration 用と検証用の EBSD は分ける（`references/type/input.md`「核生成」）。
- 単位: ΔT・過冷度は K（℃差と同値）、粒径は m に正規化（μm 表記が多い）。粒径は面積円相当径か線截距か、平均の取り方（個数/面積加重）を note に書く。
- 採用時にユーザーへ確認: 合金組成・使用 V(ΔT) モデル・平衡/非平衡の別・核生成の出典（自前 EBSD か文献か）。

## 語彙外の物性を見つけたとき
- snake_case・単位を名前に含めない・既存名と重複しない（既存と同義なら既存名を使う）。表に追加するときは本表と schema.json `property_names` の両方を更新。

## 参照
- `references/type/plan.md`（system のキー・interface_response）
- `references/type/input.md`（核生成・基板・方位・温度データ形式）
- `references/type/check.md`（V1 CFL、V6 EBSD 比較）
- `references/type/analyze.md`（EBSD 比較）
