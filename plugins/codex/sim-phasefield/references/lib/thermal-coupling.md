# 熱履歴 → 組織予測の注意事項（CA 正本。cfd / phasefield から参照）

対象: 熱流体・熱伝導解析（FLOW-3D 等）の温度履歴を ExaCA（CA）や相場（PF）の入力にする場合。節番号はガードレール（`guardrails.json` の `ref`）と対応。`ca.thermal.*` の判定は `scripts/ca_guard.py`（記録 `thermal_transfer.json`、雛形 `templates/thermal_transfer.json`）。

## 1. 受け渡しデータの解像度
- **メッシュ比**: 熱メッシュ幅 Δx_th と CA セル Δx_CA の比を記録。CA セルが細かい（Δx_th > Δx_CA）なら温度は補間で作られた値で、CA の解像度は熱場の解像度を超えない。溶融池深さ・幅が熱メッシュで数セル以上あるか（目安は経験則・要確認）。
- **補間**: 空間（線形/最近傍など）と時間（点ごとの履歴を線形補間する等）を `thermal_transfer.json: interpolation` に記録。液相線通過時刻 tl と冷却速度 cr は補間法に敏感。ピーク温度は補間で丸められる。
- **出力間隔**: 熱履歴の保存間隔 Δt_out × 冷却速度 cr ≪ 凝固温度範囲 ΔT_f（`V1.sampling_ratio_max`）。粗いと液相線通過を取りこぼし・cr が過小/過大。判定: `ca_thermal.py convert|check`、ガード `ca.thermal.output_interval` / `ca.thermal.liquidus_crossing`。
- 熱格子・Δt_out を変えたときの組織指標の変化は V2（熱側の収束）として扱う（§7）。

## 2. 物性・状態図の整合
- 液相線・固相線・潜熱・凝固温度範囲・熱物性（k, cp, ρ）を熱解析と組織計算で**同じデータ**から定義（出典・値を両 exp の `system.material` に）。例: 熱解析は固液混合域を潜熱の等価比熱で扱うのに CA は別の液相線を使う、など。
- 熱モデルは多くが平衡（過冷なし）を仮定。CA の界面応答関数（V(ΔT)）と核生成過冷度が**過冷を担う**。熱側の過冷補正・潜熱放出と二重計上/抜けがないか（`ca.thermal.undercooling_not_doubled`、manual）。
- 合金成分の違い（溶質分配・状態図の傾き）は界面応答関数の係数に入る。係数の出典・適用温度範囲を記録。

## 3. 多重の溶融・再溶融
- 多パス・多層では同一点が複数回溶融する。`ca_thermal.py convert` は点ごとの溶融-凝固サイクル数を報告（`--cycle first|last`）。採用サイクル、前の組織を基板として引き継ぐか（エピタキシャル成長）を `thermal_transfer.json: remelt` に記録（`ca.thermal.remelt_policy`）。「最後の凝固だけ」で良いかは再溶融深さと基板引き継ぎの扱い次第（ExaCA 2.1.0 の多層入力: `TemperatureFiles` に層ごとのファイルを並べ、`NumberOfLayers` より短ければ繰り返す。上面が層オフセットを含むなら `LayerOffset` を 0。version 依存。再溶融点の採用サイクルの扱いは要確認）。
- **対象外**: 固相変態・再結晶・粒成長・析出・熱履歴による再加熱での組織変化は CA/PF（凝固）の対象外。結論に明記（`ca.thermal.solid_state_scope`）。

## 4. G・R・冷却速度の定義と算出
- **G**: 液相線通過時（または液相線等温面上）の温度勾配の大きさ [K/m]。**R**: 凝固前面速度 [m/s] = 冷却速度 / G（冷却速度 = −dT/dt の液相線通過時の値 [K/s]）。**G·R** = 冷却速度、**G/R** と **G·R** が組織マップ（CET、セル/デンドライト間隔）の入力。
- 算出位置を揃える（液相線等温面上。固相線や温度ピーク位置と混ぜない）。数値微分の誤差: 熱メッシュ・Δt_out に依存。G は空間差分（メッシュ幅 ≳ 複数点）、cr は時間差分（Δt_out）。複数点の中央差分と片側差分の差を見て不確かさとする。
- 単位: ExaCA 2.1.0 の温度ファイルは速度 R ではなく液相線での冷却速度 `cr` を持つ（version 依存。cr の単位は公式未記載・要確認、tm/tl は秒）。取り違えると G·R が桁でずれる。`ca_thermal.py rates` で G, R, G·R, G/R, Hunt CET 判定。
- 純粋計算関数は `simthermal.py`（lib/thermal。`gradient_rate`, `crossings`, `cooling_rate_at`, `hunt_g_crit`）。

## 5. 流れの影響
- 熱解析（FLOW-3D 等）は対流（Marangoni・反跳圧）を含み、溶融池形状・冷却速度に反映されている。CA/PF は通常液相流動を含まず、**溶質輸送・デンドライト破片輸送・流れによる核生成源**を欠く。CET や等軸晶の核生成を CA の核生成パラメータ（密度・過冷度）で代替するときは、その値が流れの効果を含む実効値であることを明記（`ca.thermal.flow_effect`、manual）。
- 熱履歴だけを渡す場合、CA は熱解析の溶融池形状に従う。形状が流れで決まる系は熱解析側の検証（実験断面との比較）が前提。

## 6. 座標系・単位・時間原点・領域切り出し
- 座標の原点・向き（x/y/z と走査方向・造形方向の対応）、長さ・時間の単位（ExaCA 2.1.0 の温度ファイルは座標 [m]・時刻 [s]。FLOW-3D 出力の単位は要確認）、時間原点（熱解析の t=0 と CA のレイヤー開始時刻）を `thermal_transfer.json: frame` に記録（`ca.thermal.frame`）。
- 領域切り出し: CA 領域は熱解析領域の部分。切り出し範囲と境界（周期/自由）の扱い、境界近傍の不連続を `crop` に記録。切り出し境界が溶融池に近いと V4 で影響。

## 7. 検証
- **受け渡し前後の一致**: CA 入力の溶融域寸法・ピーク温度分布が熱解析と一致（`ca.thermal.melt_pool_match`）。
- 熱解析の格子・Δt_out を変えて組織指標（粒径・CET 位置）が変わらないか（V2 の一部）。
- 熱入力の不確かさ（吸収率・レーザ径・パワー）の組織への伝播（`ca.thermal.input_uncertainty`）。
- 実験（EBSD・断面組織・溶融池断面）との比較（V6）。熱解析の校正に使ったデータと組織の検証データを分ける。

## 8. 記録
- 上流 exp/job の成果物はコピーせず `design.depends_on` ＋ `thermal_transfer.json: source`（上流 exp id・パス・sha256）で参照（`ca.thermal.provenance`。ハッシュは `ca_thermal.py sha256 FILE`）。
- 変換パラメータ（補間法・Δt_out・切り出し範囲・`--tliq/--tsol/--cycle`）は `thermal_transfer.json` に記録し、job には params の差分だけ持たせる。

## 9. ExaCA 温度ファイル形式（ExaCA 2.1.0。version 依存、`system.code.version` と一致させる）
- CSV: 1 行目 `x,y,z,tm,tl,cr`、以降 6 値のカンマ区切り。x,y,z=セル座標 [m]、tm=液相線を上回った時刻、tl=下回った時刻、cr=液相線での瞬時冷却速度。倍精度推奨。
- 複数回溶融する点は複数行（行順不問、ヘッダが先頭）。最大 z を平坦な上面とみなし、複数ファイルでは一致させる。
- 代替 `.catemp`: ヘッダ・区切りなし、リトルエンディアン倍精度の x,y,z,tm,tl,cr の連続。
- 並進・鏡映の走査パターン: `TranslationCount`, `SpatialOffset`, `TemporalOffset`, `OffsetDirection`, `AlternatingDirection`。
- 要確認: cr の単位（K/s と想定、公式未記載）、座標原点と CA 領域の対応、cr の符号。
