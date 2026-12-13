# CA: analyze

## 抽出と統計
- 粒統計: `uv run python scripts/ca_grains.py grains.csv --layout grid2d|flat|points --cell-size <単位> --drop-border --check`。平均粒径（2D: 2√(A/π)、3D: (6V/π)^(1/3)）、`mean_grain_area`、粒数、平均アスペクト比（共分散の固有値比の平方根）、`equiaxed_fraction`（AR < `--equiaxed-ar`、セル数重み）。ExaCA の出力（version 依存。2.1.0 は VTK に GrainID・LayerID を含む）→ 単純配列への変換は利用者側。核生成粒の ID・列順は要確認（`ca_grains.py` docstring）。結果の比較は `system.code.version` が同じ exp 内でのみ。
- **統計の定義を揃える**: 個数重み/面積重み、最小粒径（EBSD は最小ピクセル数で除外）、境界に接する粒の扱い、断面か体積か（3D の体積統計と 2D 断面統計は一致しない。EBSD と比べるときは同じ断面で）。
- 2 つ以上の seed/水準は `ca_grains.py f1 f2 ...` で平均 ± 95% 区間。水準の収束表は `simwb.py conv`。

## 柱状晶/等軸晶遷移（CET）
- 定義を決める: 等軸晶率が閾値を超える位置、AR < 閾値の粒の割合の高さ依存、など。位置（高さ）と G・R・冷却速度の対応を作る。
- Hunt 判定との対比: `ca_thermal.py rates --G .. --R .. --n0 .. --dtn .. (--dtc | --a --n)`。CA の CET 位置が核生成パラメータ（密度・過冷度）に強く依存するため、パラメータ感度も示す（`V6`）。
- G/R–G·R 平面の組織マップ（柱状・混合・等軸）に CA の結果を載せる。G, R の算出位置は液相線等温面（`references/lib/thermal-coupling.md` §4）。

## 集合組織
- 極点図・逆極点図（IPF）: ExaCA 付属の解析出力または外部ツール（MTEX 等）。方位ファイルの離散方位数、粒数が少ないと指標が不安定（`V4`）。集合組織指標（MUD、テクスチャ指数、特定方位の面積率など）は定義を記録（`texture_index`）。
- 造形方向・走査方向と座標軸の対応を図に明記（`references/lib/thermal-coupling.md` §6）。

## EBSD 比較（V6）
- 同じ面・同じ視野面積・同じ最小粒径・同じ重み付けで、粒径分布・アスペクト比・極点図を比較。EBSD の分解能（ステップ）と CA セルサイズの関係を記録。差は分布の平均だけでなく形状（中央値・分位）で。
- 核生成パラメータをキャリブレーションに使ったデータは検証に使わない。

## 不確かさ
- `u_num = sqrt(u_disc² + u_stat² + u_size² + u_iter²)`（`verification.md`）。CA では u_disc = セル・Δt（V2）、u_stat = seed 間 SE（V3）、u_size = 領域・粒数（V4）、u_iter = 温度データ入力の不確かさ（出力間隔・補間）に対応。
- 加えて入力不確かさ: 熱入力（吸収率等）・熱解析の格子・物性・核生成パラメータの感度（`ca.thermal.input_uncertainty`）。
- 比較の有意性は 差 > 2√(u_a²+u_b²)。粒径は対数正規に近いので中央値・分位での比較も検討。

## 結論に必ず書くこと
- `design.hypothesis`（vary が QoI をどう動かすかの予想）に対し、結果・原因・考察の各所見で一致/不一致を明示する（discuss-results）。
- バックエンド・ExaCA の version は `environment.yaml` と `system.code.version` から取り、記載する。
- 固相変態・再結晶・液相流動・溶質輸送を含まない制約と、結論への影響（`ca.thermal.solid_state_scope`, `flow_effect`）。
- 外部温度データを使った場合は上流 exp・ハッシュ・変換パラメータ（`thermal_transfer.json`）。
