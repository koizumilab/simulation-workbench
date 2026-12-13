# DEM: analyze

## QoI 抽出
- ダンプ（LAMMPS/LIGGGHTS: `dump custom ... x y z radius`）→ OVITO/ParaView/LIGGGHTS post（LPP）/pizza.py、YADE は Python 内で直接。CSV の列読み込みは `simwb.py` の `load_series` を共用（スクリプト側で再実装しない）。
- 連続体量: 粗視化（Goldhirsch の coarse-graining、ガウス窓幅 ≈ 1–2 粒径）で密度・速度・応力場。窓幅依存を確認。
- スクリプト（プラグインの `scripts/`）:

| スクリプト | 用途 |
|---|---|
| `dem_packing.py <dump>` | 充填率・D10/50/90・配位数・機械的配位数・重なり率 |
| `dem_triaxial.py <csv> --eps .. --s1 .. --s3 .. [--epsv ..]` | ピーク/残留摩擦角・E50・体積膨張率 |
| `dem_seeds.py --values ..｜--csv .. --col ..` | seed 平均・SE・95%CI・2 群比較 |
| `dem_numbers.py inertial｜stiffness｜beverloo｜overlap` | 無次元数・基準式 |

## 典型的な QoI
| QoI | 手法 |
|---|---|
| 安息角 | 表面粒子の位置から線形フィット（複数方位の平均）。堆積形状の端部（壁近傍）を除外 |
| 応力–ひずみ・ピーク/残留強度 | 壁力 or Love–Weber 応力、ひずみは境界変位。sinφ = (σ1−σ3)/(σ1+σ3) |
| 充填率・配位数 | ボロノイ/検査体積、rattler（接触 < 2）を除外した機械的配位数。rattler の閾値は文献で 2〜3 とまちまち → 閾値を記録 |
| ファブリック | 接触法線の異方性テンソル（要: 接触ダンプ。LIGGGHTS: `compute pair/gran/local`、LAMMPS: `compute pair/local` + `compute property/local`。granular で使えるか・出力列はversion 依存で要確認） |
| 流量 | 出口断面の通過質量の時間平均（累積質量 vs 時間の直線フィット傾き。初期過渡除外） |
| 偏析・混合指数 | Lacey 指数など、サンプルセルサイズ依存に注意 |
| 体積変化 | ε_v の推移、膨張率 dε_v/dε_a（ダイレイタンシー角への換算は定義依存） |

## 不確かさ
- u_stat: seed 間 SE（主）。定常流はブロック平均 SE と合成。
- u_disc: Δt・剛性・粗視化比の感度。
- u_size: 粒子数・容器/粒径比の感度。
- 比較: 差 > 2·sqrt(u_a²+u_b²)（`dem_seeds.py --compare`）。

## 報告時
- キャリブレーション値は「使った実験量」「再現した QoI」「非一意性の注記」をセットで記録。
- check 未合格 job（Δt 超過・未平衡など）は除外理由を明記。
