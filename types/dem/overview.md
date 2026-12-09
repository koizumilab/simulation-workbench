# DEM の phase の特徴

- **2 段階の系の作成**: 粒子生成・充填（堆積/圧縮）で初期充填体を作り、それに荷重・流動を与える。充填体の作り方自体が結果を左右するため、P4 と P5 の境界が曖昧（充填は「前処理 run」として記録）。
- **キャリブレーションが前提**: 接触パラメータ（ヤング率・反発係数・摩擦・転がり抵抗・付着）は実験（安息角・せん断試験・落下試験）に合わせる calibration exp が必要なことが多い。
- **確率的**: 初期充填の乱数で結果がばらつく → 独立充填 n 本（V3）。
- **材料パラメータは「実物性」でなく「有効パラメータ」**: 剛性（E）は Δt のために実値より大幅に下げるのが通例。結果が E に依存しないこと（V2）を示す。
- **準静的か動的か**: 準静的解析では慣性の影響が小さいこと（I 数・不釣合力比）を V5 で確認。ヤング率を下げて Δt を稼ぐ手法の影響も確認。

| phase | DEM で特に注意すること |
|---|---|
| P1 aim | QoI: 安息角・充填率・せん断強度・応力–ひずみ・流量・偏析指数・破砕率 |
| P2 system | 粒子形状（球/クランプ/多面体）・粒度分布・接触モデル・パラメータ出典 |
| P3 design | calibration の有無、粒子数（RVE）、境界（壁/周期）、載荷速度 |
| P4 input | 充填生成（重力堆積/半径膨張/圧縮）、充填率・配位数の目標 |
| P5 run | 充填 → 安定化 → 載荷の多段、Δt、restart の出典記録 |
| P6 check | 臨界 Δt、重なり率、運動エネルギー比、不釣合力、慣性数、粒子数依存、充填ばらつき（`scripts/dem_check.py` 等） |
| P7 analyze | 粗視化（coarse-graining）で連続体量、ファブリックテンソル、seed 平均 |

## スクリプト・雛形・ガードレール
`scripts/dem_timestep.py`, `dem_check.py`（LAMMPS/LIGGGHTS ログ自動判別）, `dem_common.py`（記録読み込み・KE 比）, `simlammps.py`（lib/lammps: ログ解析・分類）, `dem_guard.py`（ガードレール判定）, `dem_packing.py`, `dem_triaxial.py`, `dem_seeds.py`, `dem_numbers.py`、`templates/type/`（`in.dem.lammps`・`in.dem.liggghts` 各 1 つ＝STAGE で堆積/載荷を切替、YADE 三軸雛形）、`references/type/guardrails.json`（ゲートで止める/警告するルール）。

**コード**: 研究室は DEM を LAMMPS（GRANULAR パッケージ）でも LIGGGHTS でも実施する。LAMMPS は `lmp -h` の Installed packages に GRANULAR があること（ビルド: `make yes-granular` / CMake `-D PKG_GRANULAR=yes`）。
