# DFT: analyze

## QoI 抽出
- pymatgen `Vasprun`/`Outcar`, ASE `read('OUTCAR')`, QE は `ase.io.read('pw.out')`。
- エネルギーは最終イオンステップの `energy(sigma->0)`（金属）または `free energy TOTEN` を一貫して使う。どちらを使ったか report に書く。

## 抽出スクリプト
```bash
uv run python scripts/dft_extract.py jobs/<job>/runs/<n>        # JSON: energy_eV, energy_per_atom_eV, max_force_eV_A, net_force_eV_A, stress_kbar, pressure_kbar, volume_A3, magmom_total
uv run python scripts/dft_extract.py jobs/<job>/runs/<n> --energy free   # VASP の TOTEN（自由エネルギー）
```
- 単位は eV, Å, kbar。QE は Ry・Ry/bohr を eV・eV/Å に換算（1 Ry = 13.605693 eV、1 Ry/bohr = 25.711 eV/Å。CODATA 2022 の Eh = 27.211386245981 eV、a0 = 0.529177210544 Å から計算: 13.6056931230 eV、25.7110337556 eV/Å。出典 NIST physics.nist.gov/cgi-bin/cuu、2026-12-12。QE 内部の定数の CODATA 年は未確認だが CODATA 2018 でも 25.711 の丸めは変わらない）。QE の `!    total energy` は `etot`（QE source `PW/src/electrons.f90` develop 2026-12-12）で、`etot = eband + (etxc-etxcc) + ewld + ehart + deband + demet + descf` と `demet`（`smearing contrib. (-TS)`、スメアリング使用時のみ出力）を含む、つまり自由エネルギー（QE docs 7.5）。VASP の `free energy TOTEN` は T*S（EENTRO）を含む自由エネルギー、`energy without entropy` はその項を除いた値（VASP tutorial Part 1、2026-12-12）。`energy(sigma->0)` の定義は公式 wiki・tutorial で確認できず（要確認。VASP forum では 0 への外挿値とされる）。QE の `total energy` は VASP の `free energy TOTEN` に対応する。
- 差を取る job 間でエネルギー定義（sigma→0 / free）を必ず揃える。
- 比較表は job の `status: passed` のみから作る。

## 典型的な QoI
| QoI | 式 | 注意 |
|---|---|---|
| 形成エネルギー | E(化合物) − Σ n_i μ_i | μ_i の参照状態（元素単体の基底状態構造、同設定で計算） |
| 欠陥形成 | E_def − E_bulk ± Σ n μ + q(E_F + E_VBM + ΔV) + E_corr | 電位整列と有限サイズ補正 |
| 吸着エネルギー | E(slab+ads) − E(slab) − E(ads 参照) | 気相分子は大きな箱で同 ENCUT |
| 表面エネルギー | (E_slab − n E_bulk)/(2A) | 両面対称スラブ、E_bulk は線形フィット |
| 障壁 | NEB/CI-NEB の最大 − 始状態 | 画像数・バネ定数の感度、端点の緩和 |
| 弾性定数 | 応力–ひずみ / エネルギー–ひずみ | ひずみ幅の線形域 |
| DOS/バンド | NSCF（密な k、ISMEAR=−5） | E_F の揃え方 |
| 状態方程式 | E–V（0.94–1.06 V0 程度）を Birch–Murnaghan でフィット → V0, B0, B0' | 各体積は固定セル（ISIF=2、ENCUT 固定）、範囲を変えて B0 の安定性 |
| 磁気 | モーメント・配置間エネルギー差 | 複数の初期配置から最低エネルギー解 |
| 仕事関数 | 真空ポテンシャル − E_F | 真空厚・双極子補正（V4） |

## 不確かさ
- u_disc: depends_on の ENCUT/k 点収束表の最終差。
- u_size: スーパーセル外挿の差。
- 汎関数誤差は数値不確かさと別に「モデル誤差」として記述（比較では相殺されることが多い）。

## 報告に必須の記録
- コード name・version・ビルド（CPU/GPU）・PP 集合（`system.code`・`environment.yaml`）。結果の比較は同じ version・ビルドの job 間でのみ。
- 採用した収束パラメータ（ENCUT, k 点密度, σ）と depends_on の参照。
- 全 job の汎関数・PP・+U・vdW・磁気配置・エネルギー定義が同一であること（差分比較の前提）。
- 比較の有意性: 差 Δ が `2 u_num`（core の verification.md）を超えるか。差が 10 meV 級のとき汎関数誤差（モデル誤差）と区別して記述。

## 補正
- ZPE・振動エントロピー（フォノン/調和近似）、スピン軌道、溶媒和、荷電補正を適用したかを表で明示。
