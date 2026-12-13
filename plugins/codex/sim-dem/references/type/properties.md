# DEM: properties — 必要な物性値

LAMMPS granular の exp 設計で必要な粒子・接触の物性。接触モデルのパラメータ（`system.contact_params`、params の `E` `nu` `e` `mu_s` `mu_r`）との対応を併記。

| property_name | 標準単位 | 何に使うか | 温度・組成依存 | 主な出典の種類 | 必須/任意 |
|---|---|---|---|---|---|
| particle_density | kg/m^3 | `particles.density`。質量・時間刻み | 材料固有 | データシート・ピクノメータ測定 | 必須 |
| youngs_modulus | Pa | params `E`。Hertz 系の剛性（ソフト化する場合は有効値で記録） | 材料固有 | 文献・データシート | 必須 |
| poisson_ratio | 無次元 | params `nu` | 材料固有 | 同上 | 必須 |
| restitution_coefficient | 無次元 | params `e`。法線減衰（`damping`） | 衝突速度依存 | 落下・衝突試験・文献 | 必須 |
| sliding_friction_coefficient | 無次元 | params `mu_s`。接線の Coulomb 摩擦 | 表面状態・湿度依存 | 傾斜板・せん断試験・キャリブレーション | 必須 |
| rolling_friction_coefficient | 無次元（モデルにより長さ） | params `mu_r`。転がり抵抗（モデルで定義が異なる） | 粒子形状の代用 | 安息角などからキャリブレーション | 必須 |
| twisting_friction_coefficient | 無次元 | ねじり抵抗（使うモデルのみ） | — | キャリブレーション | 任意 |
| particle_diameter_d50 | m | `particles.d50`。粒径分布の代表径 | — | ふるい・レーザー回折 | 必須 |
| particle_diameter_d10 | m | 粒径分布の幅 | — | 同上 | 任意 |
| particle_diameter_d90 | m | 同上 | — | 同上 | 任意 |
| particle_size_distribution | — | `particles.size_distribution`（分布形・bin） | — | 同上 | 必須 |
| particle_sphericity | 無次元 | 形状の球近似の妥当性・転がり抵抗の根拠 | — | 画像解析 | 任意 |
| cohesion_surface_energy | J/m^2 | 凝集接触モデル（JKR 等）使用時のみ | 湿度・表面状態依存 | 文献・キャリブレーション | 任意 |
| wall_youngs_modulus | Pa | 容器・壁の接触（粒子-壁） | 材料固有 | データシート | 任意 |
| wall_friction_coefficient | 無次元 | 粒子-壁の摩擦 | 表面粗さ依存 | 実験・キャリブレーション | 任意 |
| reference_angle_of_repose | deg | 検証・キャリブレーションの目標（`qoi: angle_of_repose`） | 測定法依存 | 実験・論文 | 任意 |
| reference_bulk_density | kg/m^3 | 同上（充填の目標） | 充填法依存 | 実験・論文 | 任意 |
| reference_friction_angle | deg | 同上（三軸/せん断試験の目標） | 拘束圧依存 | 実験・論文 | 任意 |

## 調べ方の注意
- 実材料の E をそのまま使うと時間刻みが極小になる（Rayleigh 時間刻みの上限）。ソフト化した有効 E を使う場合は、元の値と有効値の両方を note に残し、`mean_overlap_ratio` 等の判定（`references/type/check.md`）と整合させる。
- 反発係数は衝突速度・相手材（粒子-粒子か粒子-壁か）で変わる。測定条件を note に。
- 摩擦係数は測定法（静止/動摩擦、傾斜板/せん断箱）で値が違う。転がり抵抗・ねじりは接触モデル（`rolling` / `twisting` の種類）ごとに定義・次元が異なるため、モデル名を note に書き、LAMMPS の定義との対応は要確認。
- 粒径は個数基準か体積基準か（d50 の定義）を明記。単位は m（mm・μm 表記を換算）。
- 摩擦・転がり抵抗は多くが直接測定できずキャリブレーション値。文献値を使う場合は同じ接触モデル・粒子形状の出典に限る。
- 採用時にユーザーへ確認: 接触モデル（Hertz/Hooke、粘着の有無）、実粒子とのスケーリング（粒径・E）、キャリブレーションの目標試験。

## 語彙外の物性を見つけたとき
- snake_case・単位を名前に含めない・既存名と重複しない。追加時は本表と schema.json `property_names` を同期。

## 参照
- `references/type/plan.md`（system のキー・QoI の定義）
- `references/type/input.md`（LAMMPS granular・必要な値の決め方・キャリブレーション入力）
- `references/type/check.md`（検証手法）
