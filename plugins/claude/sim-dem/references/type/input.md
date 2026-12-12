# DEM: input

## 構成（DRY）
- 基準 input（`in.dem.lammps` または `in.dem.liggghts`）は job 直下に置き、job の差分は `params` だけ。実行時に `-var NAME 値`（SEED, DT, YM, MU, VLID, STAGE …）で流し込む。充填体 restart などの共有成果物は参照 job（`j00-ref-*`）の run を参照。複数 exp で使う資源（共通の充填体・STL・粒度分布）は `design.inputs_from` かパス + sha256 で参照（コピーしない）。
- 雛形（プラグイン内 `templates/type/`）: `in.dem.lammps`（LAMMPS）、`in.dem.liggghts`（LIGGGHTS）、`triaxial_yade.py`（YADE）。LAMMPS/LIGGGHTS の雛形は同名の変数ブロックを持ち、`STAGE=1` 堆積→安定化→restart、`STAGE=2` restart→上面 lid 載荷。LAMMPS の `LAT=1` は側方応力サーボ（三軸）。いずれも実機未検証で、構文は使用 versionの manual で確認（要確認）。
- YADE: Python スクリプト（`O.engines`, `FrictMat`, `PeriTriaxController`）。

## LAMMPS（GRANULAR）で DEM を書く
前提: GRANULAR パッケージ入りのビルド（`lmp -h`）。version で構文が変わる箇所は要確認。

| 要素 | 書き方 |
|---|---|
| 基本 | `units si` / `atom_style sphere` / `atom_modify map array` / `newton off`（examples/pour 準拠。on でも動くかはversion 依存・要確認）/ `comm_modify vel yes`（接触計算にゴースト粒子の速度が必要。旧称 `communicate single vel yes`）/ `neighbor <skin> bin`・`neigh_modify delay 0 every 1 check yes` |
| 接触（推奨） | `pair_style granular` + `pair_coeff * * <normal> <tangential> [rolling] [twisting] [damping]` |
| normal | `hooke k damp` / `hertz kn damp` / `hertz/material E damp nu`（E, nu から Hertz 係数）。`damp` は法線減衰係数で、反発係数 e との対応は damping・モデル依存 → 単粒子落下で e を校正（V6）。`damping tsuji` で `damp` を e として扱うかは要確認 |
| tangential | `tangential mindlin k_t x_gamma mu_t`（`k_t=NULL` で E, nu から算出。`hertz/material` と併用）/ `linear_history k_t x_gamma mu_t` / `linear_nohistory x_gamma mu_t`。`mindlin_rescale` 等の派生は要確認 |
| rolling / twisting | `rolling sds k_roll gamma_roll mu_roll`、`twisting marshall`（引数なし）/ `twisting sds k gamma mu`。引数順は要確認 |
| damping | `damping viscoelastic`（`hertz/material` の既定）/ `velocity` / `mass_velocity` / `tsuji` |
| 旧スタイル | `pair_style gran/hooke/history` / `gran/hertz/history Kn Kt gamma_n gamma_t xmu dampflag [limit_damping]`（Kt=NULL で Kn の 2/7 倍）。新規は `granular` 推奨。旧スタイルの存続はversion 依存・要確認 |
| 積分 | `fix integr all nve/sphere`（回転も積分。球で `update dipole` 不要） |
| 重力 | `fix grav all gravity 9.81 vector 0 0 -1` |
| 壁（平面） | `fix w all wall/gran granular <pair_coeff と同じ係数列> zplane 0.0 NULL`（`xplane lo hi` / `yplane` / `zcylinder R`。`NULL` で片側なし）。旧: `fix w all wall/gran hertz/history Kn Kt ... zplane 0.0` |
| 壁（region） | `fix w all wall/gran granular <係数列> region <regionID>`（`region` の `side in/out`、`move`/`rotate` で動く壁。移動量は箱の基準位置からの変位の equal 変数 `v_x`。`vdisplace(x0,v)` は run ごとに基準が戻るため、雛形は `step` から自前で作る）。STL メッシュ壁は標準では無い（要確認） |
| 粒子生成（堆積） | `fix ins all pour N type seed vol <frac> <Ntry> region <ID> diam one D dens rho rho vel vxlo vxhi vylo vyhi vz`（`poly` で多分散）。region は箱内の block/cylinder |
| 粒子生成（ランダム配置） | `create_atoms 1 random N seed <regionID> overlap <D> maxtry <n>` → `set type 1 diameter D` → `set type 1 density rho`（diameter を先に） |
| 粒子生成（連続投入） | `fix dep all deposit N type M seed region <ID> near <R> attempt <n> vz ...`。球の径・密度の指定は pour か `set` を使う（deposit 単独での指定は要確認） |
| 固定粒子 | `fix fr grp freeze`（力・トルクを 0。グローバル 3 ベクトル `f_fr[1..3]` で合力を読める → 壁反力に使える）。`velocity` と併用して動く壁粒子 |
| 接触力・配位 | `compute pair/local dist force ...` と `compute property/local patom1 patom2`（granular での対応可否と出力列は要確認）。LIGGGHTS の `compute pair/gran/local` の代替。配位数は `compute contact/atom`（granular 対応は要確認） |
| エネルギー | `compute kt all ke`（並進）/ `compute rke all erotate/sphere`（回転）。thermo の `ke` は温度の自由度に依存するため `compute ke` を推奨。粒子数が変わる系は `compute_modify thermo_temp dynamic/dof yes`（旧 `dynamic yes`。要確認）。granular は弾性エネルギーを標準で出さない（要確認）→ KE 比の基準は `params.e_ref` |
| thermo | `thermo_modify lost ignore norm no`（流出を黙殺するので粒子数の推移を監視） |
| 時間刻み | LAMMPS には `fix check/timestep/gran` 相当が無い。`uv run python scripts/dem_timestep.py` で Δt を事前に決める（推奨 = min(frac·Δt_R, t_c/N)。frac, N は thresholds.json `V1.dt_rayleigh_frac`, `V1.hertz_steps_min`）。実行後はログの `Dangerous builds`、`dem_check.py --dt-rayleigh` で確認 |
| 出力 | `dump d all custom N post/dump.x id type x y z radius`（`dem_packing.py` 用）。`restart N file` / `write_restart` |

### LIGGGHTS との構文差
| 項目 | LIGGGHTS | LAMMPS（GRANULAR） |
|---|---|---|
| atom_style | `granular` | `sphere` |
| 通信 | `communicate single vel yes` | `comm_modify vel yes` |
| 接触 | `pair_style gran model hertz tangential history` + `pair_coeff * *` | `pair_style granular` + `pair_coeff * * hertz/material E damp nu tangential mindlin ...` |
| 材料定義 | `fix property/global youngsModulus / poissonsRatio / coefficientRestitution / coefficientFriction`（`peratomtype`・`peratomtypepair`） | 係数は `pair_coeff` に直接。反発係数は直接指定不可（damp を校正） |
| 転がり抵抗 | `rolling_friction cdt` + `coefficientRollingFriction` | `rolling sds ...` |
| 壁 | `fix wall/gran model hertz tangential history primitive type 1 zplane 0` / `mesh n_meshes 1 meshes ...` | `fix wall/gran granular <係数> zplane 0 NULL` / `region ID` |
| STL メッシュ | `fix mesh/surface`, `mesh/surface/stress`, `move/mesh` | 標準では無い（`region` の組合せ） |
| 粒子 | `fix particletemplate/sphere` + `particledistribution/discrete` | `fix pour` の `diam`/`dens`、`create_atoms random` + `set` |
| 挿入 | `fix insert/pack`, `insert/stream` | `fix pour`, `fix deposit` |
| Δt 監視 | `fix check/timestep/gran`（`f_ts[1]`, `f_ts[2]`） | 無し（事前計算 + `Dangerous builds`） |
| 接触ダンプ | `compute pair/gran/local` | `compute pair/local`（要確認） |
| restart | `read_restart` 後に材料・壁・fix を再定義 | `read_restart` 後に `pair_style`/`pair_coeff`・壁・fix を再定義（pair の係数が restart に残るか・接触履歴は要確認） |
| 実行ファイル | `lmp_liggghts` | `lmp` / `lmp_mpi` |
| ログの終了行 | `Total wall time` | 同じ（`dem_check.py` が自動判別: 先頭行 `LIGGGHTS`/`LAMMPS`、`--code` で指定） |

## 段階（input/run の境界）
1. 粒子生成・充填（堆積/圧縮/半径膨張）→ 2. 安定化（KE 減衰）→ 3. restart/ダンプ保存 → 4. 載荷・流動。1–3 は「前処理 run」として独立 job にし、本計算 job は restart を読む（`runs[].restart_from` に出典 run）。

## 必要な値の決め方
| 量 | 手順 |
|---|---|
| Δt | `uv run python scripts/dem_timestep.py --E --nu --rho --rmin [--rmax] --v <最大衝突速度> [--kn]`。推奨 Δt = min(0.2Δt_R, t_c/20)。最大衝突速度は落下 √(2gH)・壁速度・せん断速度の最大 |
| 載荷速度 | `uv run python scripts/dem_numbers.py inertial --velocity v --height h --d --rho --p` で I < 1e-3 |
| 剛性（E）スケーリング | 実材料の E（ガラス ~ 数十 GPa）は Δt が極小になるため下げる（~1e6–1e8 Pa）。κ=(E*/p)^(2/3) を記録し、V2 で E 感度を確認 |
| 粒子数 | RVE 目安（V4）。容器/粒径比 ≥ 10–20 |
| 初期充填の seed | job ごとに別（`${SEED}`）。同一 seed の再利用は意図的な場合のみ |

## 点検表（dry-check）
| 項目 | 確認 |
|---|---|
| 単位 | SI で統一（`units si`）。粒径・密度・E の桁（半径と直径の取り違えに注意） |
| Δt | `Δt/Δt_R` ≤ `V1.rayleigh_ratio_max`（`Δt_R = π R √(ρ/G) / (0.1631ν + 0.8766)`、最小粒子で評価、`dem_timestep.py`）、Hertz 衝突時間の 1/`V1.hertz_steps_min` 以下。ガードレール `dem.dt.rayleigh_ratio`（error） |
| 接触パラメータ | 全材料組合せ（粒子–粒子、粒子–壁、type 数と `peratomtypepair` の行列サイズ / `pair_coeff`）を定義。ガードレール `dem.contact.all_pairs`（error）、`dem.contact.wall_params`（manual） |
| 粒度分布 | 生成された粒径ヒストグラムが目標分布と一致（`dem_packing.py` の D10/D50/D90） |
| 初期充填 | 生成後の充填率・配位数・重なりが目標（初期重なり ≪ 粒径の 1%） |
| 挿入 | 挿入領域に目標粒子数が入る体積か（φ_max の目安 0.64 に対し余裕）、`overlapcheck` の有無 |
| 境界 | 壁メッシュの法線・位置、周期方向、ドメインに粒子が収まる、メッシュ要素サイズ ≥ 粒径程度 |
| 重力・載荷 | 方向・速度・ひずみ速度、サーボ制御のゲイン |
| neighbor | skin ≈ 最大粒径程度、bin サイズ |
| seed | 粒子挿入の seed が job ごとに異なり記録 |
| 出力 | 粒子ダンプ間隔（`x y z radius` を含む）、熱力学量（ke、LIGGGHTS は `f_ts[1]`/`f_ts[2]`、壁力）、restart の保存間隔 |
| 再開 | restart から Δt・載荷速度が同じ。出典 run とハッシュを記録（`dem.input.restart_provenance`） |
| job 間差分 | vary と seed 以外の差なし（基準 input + params の `-var` のみ） |

## キャリブレーション入力
- キャリブレーション exp では μ_s, μ_r, e などを vary、他は固定。比較対象の実験条件（容器寸法・試料量・操作速度）を input に再現。粗視化粒子を使う場合はスケーリング則を system に記す。
