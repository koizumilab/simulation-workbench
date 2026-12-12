# 未確定事項: shared（core・lib）

件数: 16

## core/

- `core/references/failures.md:13` `detail` / 症状 → 原因の仮説（1 文）。確信が無ければ「要確認」を付す
- `core/scripts/simcheck.py:142` failure = Failure("unknown", detail="fail の原因を分類できない（要確認）",
- `core/scripts/simcheck.py:506` (subcategory, 正規表現, 確実か)。確実でない（他の原因もあり得る）ものは「要確認」を detail に付ける。
- `core/scripts/simcheck.py:564` detail = f"{cat}/{sub}" + ("" if sure else "（要確認: 他の原因の可能性）")
- `core/scripts/simcheck.py:569` "（要確認: resources_used と pbs.log を照合）", es_txt, "report")

## lib/lammps/（使う種別: md, dem）

- `lib/lammps/simlammps.py:27` 新しい LAMMPS: "  Time step     : 1e-05"。入力エコー: "timestep 1e-5"（バージョン依存・要確認）
- `lib/lammps/simlammps.py:30` (regex, category, subcategory, 説明)。上から最初に一致したものを採る。層の上流を先に。文言はバージョン依存（要確認）。
- `lib/lammps/simlammps.py:36` (r"Neighbor list overflow", "input", "parameter", "近接リストあふれ（neigh_modify one の不足。要確認）"),
- `lib/lammps/simlammps.py:212` return sc.Failure("input", "parameter", f"ERROR: {text[:100]}（要確認: 入力値・組合せの誤りと推定）",

## lib/thermal/（使う種別: cfd, phasefield, ca）

- `lib/thermal/simthermal.py:77` """先端過冷度 ΔTc = (a V)^(1/n)（べき乗近似。a, n は KGT 等へのフィットで合金ごと。要確認）。"""
- `lib/thermal/simthermal.py:87` 文献（Hunt 1984, Gäumann 2001）で要確認。ΔTc<=ΔTn は核生成が起きず G_c=0。"""
- `lib/thermal/thermal-coupling.md:6` **メッシュ比**: 熱メッシュ幅 Δx_th と CA セル Δx_CA の比を記録。CA セルが細かい（Δx_th > Δx_CA）なら温度は補間で作られた値で、CA の解像度は熱場の解像度を超えない。溶融池深さ・幅が熱メッシュで数セル以上あるか（目安は経験則・要確認）。
- `lib/thermal/thermal-coupling.md:17` …。上面が層オフセットを含むなら `LayerOffset` を 0。version 依存。再溶融点の採用サイクルの扱いは要確認）。…
- `lib/thermal/thermal-coupling.md:23` 単位: ExaCA 2.1.0 の温度ファイルは速度 R ではなく液相線での冷却速度 `cr` を持つ（version 依存。cr の単位は公式未記載・要確認、tm/tl は秒）。取り違えると G·R が桁でずれる。`ca_thermal.py rates` で G, R, G·R, G/R, Hunt CET 判定。
- `lib/thermal/thermal-coupling.md:31` 座標の原点・向き（x/y/z と走査方向・造形方向の対応）、長さ・時間の単位（ExaCA 2.1.0 の温度ファイルは座標 [m]・時刻 [s]。FLOW-3D 出力の単位は要確認）、時間原点（熱解析の t=0 と CA のレイヤー開始時刻）を `thermal_transfer.json: frame` に記録（`c…
- `lib/thermal/thermal-coupling.md:49` 要確認: cr の単位（K/s と想定、公式未記載）、座標原点と CA 領域の対応、cr の符号。
