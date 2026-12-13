# MD: analyze

## QoI 抽出
- LAMMPS log: `lammps-logfile`/pandas、トラジェクトリ: MDAnalysis, OVITO, MDTraj。GROMACS: `gmx energy`, `gmx msd`, `gmx rdf`。
- extend した run は連結して 1 本に（重複フレーム除去）。平衡化区間 t0 は check の値を使用。
- 抽出: `md_extract.py <log|xvg> -o x.csv` → `simwb.py concat <out.csv> r1.csv r2.csv ...` → `simwb.py blockavg x.csv --col <n>`。GROMACS の .edr は `echo "Potential Density ..." | gmx energy -f md.edr -o energy.xvg`。
- 拡散係数: `md_msd.py msd.xvg --tunit ps --lunit nm [--temp T --eta η --box L]`（MSD は非折返し座標、複数時間原点平均）。seed ごとに D を出して平均 ± t·s/√n。

## 典型的な QoI
| QoI | 手法 | 不確かさ |
|---|---|---|
| 密度・エンタルピー | 時間平均 | ブロック平均 SE + seed 間 |
| 拡散係数 | MSD 線形域の傾き / (2d)（3D: /6） | 区間・seed の分散、Yeh–Hummer 補正 |
| 粘度 | Green–Kubo（応力自己相関）/ Einstein / NEMD | 打ち切り時間感度、多数の短い試行 |
| 熱伝導率 | Green–Kubo / Müller-Plathe / NEMD | サイズ依存（フォノン平均自由行程） |
| RDF・配位数 | ヒストグラム平均 | ブロック間ばらつき |
| 応力–ひずみ | 非平衡 MD | ひずみ速度・温度・seed 依存 |
| 自由エネルギー | TI / FEP（MBAR）/ umbrella（WHAM/MBAR）/ metadynamics | bootstrap、窓数・時間の収束 |

## 記録
- code name・version・バックエンド・精度・力場ファイルの version（`system`・`environment.yaml`）を報告に書く。比較は同じ構成の job 間のみ。

## 不確かさ
- u_stat: ブロック平均 SE または seed 間 SE（大きい方）。
- u_size: 1/L 外挿・補正量。
- u_disc: Δt 比較の差（通常小）。

## 注意
- 平均化に使う区間は check で決めた t0 以降のみ。解析中に t0 を動かして SE を小さくしない。
- 粘度・熱伝導率の Green–Kubo は ACF 積分のプラトー（打切り時間）を図示して根拠にする。プラトーが無ければ報告しない。
- 比較は差 > 2√(SE_a² + SE_b²)。SE は g 補正または seed 間（大きい方）。
- 結果表・図は `analysis/` に置き、README へはパスと数値の要点のみ。
