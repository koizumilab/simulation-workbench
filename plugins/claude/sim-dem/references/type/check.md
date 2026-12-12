# DEM: check— 検証手法

自動化: `uv run python scripts/dem_check.py runs/<n>`（V0/V1 を判定し job.yaml `verification` 用 YAML を出力、fail で終了コード 1）。他は各節のスクリプトを参照。`dem_*.py` は LIGGGHTS ログ形式（LAMMPS 系 thermo）前提。YADE は自作 recorder の CSV を `dem_seeds.py`/`dem_triaxial.py` で処理し、V0/V1 は手動判定。

## V0 正常終了
| 確認 | LIGGGHTS | YADE |
|---|---|---|
| 終了マーカー | log 末尾 `Total wall time`（無い = 途中終了/walltime 切れ） | スクリプトが書く完了マーカー（`O.run(); O.wait()` 後の出力ファイル）、終了コード |
| エラー | `ERROR`、`Lost atoms`、thermo の `nan`/`inf` | Python 例外の traceback、`nan` を含む出力 |
| 粒子数 | thermo `atoms` が意図せず減少（`thermo_modify lost ignore` で流出を黙殺していないか） | `len(O.bodies)`、`O.bodies` の座標が箱外に出ていないか |
| 警告 | `WARNING` の件数・種類 | Python 側の警告 |
| 出力 | ダンプのフレーム数と最終ステップが予定通り | 同左 |
- 注意: `thermo_modify lost ignore` は粒子流出で止まらず、`dem_check.py` は `atoms` 列の減少を note に出す。意図した削除（シンク等）か判断。

## V1 時間積分・接触の解像度
- **Δt / Δt_R ≤ 0.2–0.3**（Rayleigh）かつ衝突時間を 20 ステップ以上で解像。事前計算: `uv run python scripts/dem_timestep.py --E .. --nu .. --rho .. --rmin .. --v <最大衝突速度> --dt <Δt>`。
- 実行中の比: `fix check/timestep/gran` を thermo に出す（`templates/type/in.packing.liggghts`）。`dem_check.py` が最大値を閾値（既定 0.3、`--max-rayleigh/--max-hertz`）と比較。列の並びと Hertz 比の定義は使用 versionの manual で確認（要確認）。
- Δt_R は**最小粒子半径**で評価（多分散は粒径分布の下端）。剛性スケーリング後の E で評価。
- **最大/平均重なり**: 平均 < 0.5%・最大 < 1–2%（接触する小さい方の粒径比）。`uv run python scripts/dem_packing.py <dump>` で集計。Hertz の予測 δmax は `dem_timestep.py` の `δmax/d_min` と比較し、実測がこれを大きく超える場合は Δt 不足か準静的でない。
- **サーボ・制御の収束**: 目標応力（拘束圧）に対し誤差 < `V1.servo_error_rel`、サーボゲインで振動していない。
- **エネルギー収支**: 弾性・運動・摩擦散逸・減衰散逸・外部仕事（YADE `energy` tracker）。LIGGGHTS/LAMMPS は標準では散逸を出さないので運動エネルギーと壁力の推移で代替。不明な増加 = 数値不安定。

## V2 離散化・数値パラメータ
- Δt 半減（または 0.05–0.3 の Δt/Δt_R 掃引）で QoI 差 < seed 間 SE。**同じ初期充填（restart）から**の差で見ると seed ばらつきを除ける（ただしカオス的分岐のため最終的には統計差で判断）。
- 剛性（E）スケーリング: E を 2 水準以上で QoI が不変。密充填の応力–ひずみ初期勾配は E 依存なので、準静的 QoI（強度・摩擦角・充填率）で評価。剛性数 κ = (E*/p)^(2/3)（`dem_numbers.py stiffness`）を併記し、剛体極限に十分近いか（閾値は文献依存・要確認）。
- 粗視化比（代表粒子サイズ）の感度。
- 接触モデル実装差（Hertz–Mindlin の履歴・tangential 実装オプション）は結果に影響 → モデル名・オプションを job.yaml に記録。

## V3 統計収束
- **独立充填 n 本**（n ≥ `V3.n_seeds_min`、推奨 5）: seed を変えた充填で QoI の平均 ± t·s/√n。`uv run python scripts/dem_seeds.py --values ... --tol <aim 許容差>` または `--csv`。充填率・配位数の初期ばらつきも記録（`dem_packing.py`）。
- **比較時**: 2 条件の差が `2·sqrt(SE_a²+SE_b²)` を超えるか（`dem_seeds.py --compare`）。**同一 seed 群を条件間で共有**するとペア比較で分散が下がる（seed を揃えた場合のみ）。
- **定常流（シュート・ミキサー・ホッパー流量）**: 初期過渡の除去と時間平均のブロック平均 SE（`uv run python scripts/simwb.py blockavg`）。
- **粒子レベル統計**: 粒子数が少ない領域（壁近傍・せん断帯）の局所平均は bin 内粒子数で SE を評価。
- 局所化（せん断帯）が出る系は seed 間ばらつきが大きく、後半（残留）挙動は n を増やす。

## V4 系サイズ・境界
- RVE: 粒子数を増やして応力–ひずみ・ピーク強度が不変（目安 数千–数万粒子、粒度分布が広いほど多く）。
- 容器/粒径比 ≥ `V4.box_to_particle_ratio_min`（目安 10–20）、壁摩擦の感度。周期境界と壁境界の比較。
- ホッパー・シュート: 開口/粒径比、Beverloo 式の適用範囲（閉塞域を避ける: D0/d が十分大きい）。
- 粒子形状の解像（クランプの球数）を変えた感度。
- 充填高さ（Janssen 効果で底面圧が頭打ちになる系では高さ依存）。

## V5 物理整合（準静的・平衡）
- **運動エネルギー比** 最終 KE/E_ref ≤ `V5.ke_ratio_max` で静的平衡。`dem_check.py --ke-col <列> --epot-col <基準エネルギー列>` または `--e-ref <J>`（総質量×g×高さなど）で V5 を判定（弾性エネルギーは自作 compute/変数が必要。LIGGGHTS/LAMMPS 標準 thermo には無い・要確認）。LAMMPS 雛形の KE 列は `c_kt`（`compute ke`）。
- **不釣合力比**（平均不釣合力 / 平均接触力）< `V5.unbalanced_force_ratio_max`（YADE `unbalancedForce()`）。
- **慣性数** `I = γ̇ d √(ρ/p) < V5.inertial_number_max`（準静的、`uv run python scripts/dem_numbers.py inertial`）。`V5.inertial_number_max`〜`V5.inertial_dense_max` は密な流れ域、それ以上は衝突流。ρ は粒子材料密度、p は拘束圧、γ̇ は載荷速度/試料高さ等から。
- **載荷速度感度**: 載荷速度を 1/2 にして QoI 不変（I 数掃引 exp と対応）。
- 応力テンソル: 粒子–接触からの応力（Love–Weber）と壁力からの応力の一致、平衡時の対称性。
- 質量保存（粒子数・総質量）、重力下の底面反力 = 総重量（定常時）。
- 減衰（局所減衰・粘性減衰）が動的問題の結果を歪めていないか（動的問題では局所減衰 0 を検討、減衰を変えた感度）。
- 充填の質: 充填率・機械的配位数 Z_m（rattler 除去、`dem_packing.py`）が目標範囲。乱れた密充填（RCP）の球は φ ≈ 0.64、Z ≈ 6（摩擦なし極限）が参照値だが、摩擦ありでは低充填・低 Z になるのが正常。

## V6 検証（validation）
- 安息角（静的/動的）、かさ密度・充填率、三軸/一面せん断の強度包絡（`dem_triaxial.py`）、ホッパー流量（Beverloo 式、`dem_numbers.py beverloo`。C≈0.55–0.65・k≈1.3–1.5 は球の典型値で、実験で再フィットするのが望ましい）、衝突反発（単粒子落下で e を再現）、偏析。
- 解析解: 単粒子衝突（Hertz の衝突時間・最大重なり、`dem_timestep.py`）、2 粒子接触の力–変位、自由落下（重力・減衰なし）。
- 実験の誤差範囲内か。キャリブレーションに使った量と検証に使う量を分ける（同じ量で合わせて同じ量で検証しない）。キャリブレーションの非一意性（μ_s と μ_r が相補的）に注意。

## V7 再現性
- 並列分割が変わると軌道が分岐するのは正常。統計量が SE 内で一致することを確認。seed・分割数・コード・コンパイルの versionを記録。
- 同一設定・同一並列数の再実行（バイナリ一致を期待できるかは実装依存・要確認）。
- 充填段を restart で共有する場合、その restart のハッシュ/出典 run を記録。

## 失敗パターン
分類は `core/references/failures.md`（層: scheduler → resource → software → input → numerical → physical）。`dem_check.py` は PBS 層（walltime/メモリ超過など）→ アプリログの順に判定し `failure:` を出す。

| 症状 | 原因 | category / subcategory | action | 対処 |
|---|---|---|---|---|
| walltime 超過（`PBS: job killed: walltime`、ログ途中切れ） | 載荷・堆積ステップ数が資源見積りを超過 | resource / timeout | extend | restart から継続。`restart N` を定期保存 |
| メモリ超過・OOM | 粒子数・近接リスト膨張 | resource / memory | fix-resources | mem 増、粒子数・skin 見直し |
| 入力ファイル/メッシュが開けない（`Cannot open`） | パス・STL・restart の誤り | input / missing_file | fix-input | パス・ハッシュ確認 |
| `Unrecognized ...`、`Illegal ... command` | 構文エラー・version 差（LAMMPS/LIGGGHTS 取り違え） | input / syntax | fix-input | 構文差対応表（input.md）、`lmp -h` のパッケージ |
| その他 `ERROR`（値域・組合せ・未定義の type） | 接触パラメータ・type 数の不整合 | input / parameter | fix-input | `dem.contact.all_pairs` の確認 |
| `Lost atoms` で停止 | 粒子が箱外へ飛散（壁すり抜け・Δt 過大） | numerical / instability | fix-input | 壁・メッシュ確認、Δt↓、箱を広げる |
| thermo に `nan`/`inf` | 発散（Δt 過大・初期重なり過大） | numerical / nan | fix-input | Δt↓、充填をゆっくり、`overlapcheck`（LIGGGHTS）/ `overlap`（`create_atoms`） |
| 粒子が飛散・エネルギー増加 | Δt 過大・初期重なり過大 | numerical / instability | fix-input | Δt/Δt_R を `V1.rayleigh_ratio_max` 以下に |
| `Dangerous builds` > 0 | 近接リスト更新漏れ | numerical / instability | fix-input | `neigh_modify` の every/delay/check、skin |
| MPI_ABORT / segfault | 最初に落ちた rank のエラー | software / mpi_abort, crash | report | 原因ログ確認 |
| 終了マーカー無しで原因ログ無し | kill・walltime（pbs.log に証拠なし） | unknown（または scheduler / terminated） | report | `qstat -x` で確認 |
| KE が下がらない（未平衡） | 減衰不足・載荷速度過大・Δt 過大 | physical / nonphysical（V5） | extend | 安定化延長、減衰を安定化段のみ強める |
| 粒子が壁をすり抜ける | 壁メッシュ法線・Δt・高速、メッシュ要素が粒子より小さい/重なり | numerical / instability | fix-input | メッシュ確認、Δt↓、壁速度↓ |
| 応力が振動して収束しない | 減衰不足・サーボゲイン過大 | numerical / instability | fix-input | 局所減衰、ゲイン調整、載荷速度↓ |
| 充填率が目標に届かない | 生成手法・摩擦 | （判定は人。V5 で記録） | redesign | 摩擦を一時的に下げて圧縮、半径膨張法、振動/タッピング |
| 粒子挿入が途中で止まる / 目標数に達しない | 挿入領域が埋まった | （V0 の粒子数 note） | fix-input | 挿入領域を広げる・複数回に分ける、`insert_every`（LIGGGHTS）/ `fix pour` の Ntry |
| ステップ速度が急に低下 | 近接リストの膨張、負荷不均衡 | （性能。V0 は pass） | fix-input | neighbor skin、`balance` |
| seed 間で大きくばらつく | 粒子数不足・局所化 | （V3 で判定） | redesign | 粒子数↑、試行数↑ |
| 準静的なのに載荷速度で強度が変わる | 慣性効果（I 大） | physical / nonphysical（V5） | redesign | 載荷速度↓、I < `V5.inertial_number_max` を確認 |

## ガードレール
`references/type/guardrails.json`（`dem_guard.py` が判定、manual は人が ack）。error はゲートを止め、waiver で理由付き解除のみ。warn は記録して続行。

| id | gate | severity | 判定 |
|---|---|---|---|
| `dem.dt.rayleigh_ratio` | input | error | `dem_guard.py dt_ratio` |
| `dem.contact.all_pairs` | input | error | `dem_guard.py contact_pairs` |
| `dem.contact.wall_params` | input | error | manual |
| `dem.input.restart_provenance` | input | warn | manual |
| `dem.design.box_to_particle` | design | warn | `dem_guard.py box_ratio` |
| `dem.design.calibration_separation` | design | warn | manual |
| `dem.design.stiffness_scaling` | design | warn | manual |
| `dem.design.seed_count` | design | warn | `dem_guard.py seed_count` |
| `dem.input.inertial_number` | input | error | `dem_guard.py inertial`（`params.quasistatic: true` の job のみ。params からの見積り） |
| `dem.check.dangerous_builds` | check | warn | `dem_guard.py dangerous_builds` |
| `dem.check.overlap` | check | warn | manual |
| `dem.phys.packing_fraction_range` | check | error | builtin `phys.range`（φ ∈ (0,1]） |
| `dem.phys.coordination_nonneg` | check | error | builtin `phys.range`（Z, Z_mech ≥ 0） |
| `dem.phys.particle_count_conserved` | check | error | builtin `phys.balance`（載荷段の Atoms 保存） |
| `dem.phys.inertial_regime` | check | error | builtin `phys.regime`（実測 I） |
| `dem.phys.ke_ratio_range` | check | error | builtin `phys.range`（KE 比 ≤ `V5.ke_ratio_max`） |
| `dem.phys.energy_balance` | check | error | `dem_guard.py energy_balance` |
| `dem.phys.unbalanced_force` | check | warn | `dem_guard.py unbalanced_force`（準静的） |
| `dem.phys.angle_bounds` | analyze | error | builtin `phys.range`（0–90 度） |
| `dem.phys.strength_nonneg` | analyze | error | builtin `phys.nonneg` |
| `dem.phys.packing_fraction_plausible` | analyze | warn | builtin `phys.plausible`（φ 0.3–0.75） |
| `dem.phys.angle_plausible` | analyze | warn | builtin `phys.plausible`（10–60 度） |
| `dem.phys.strength_plausible` | analyze | warn | builtin `phys.plausible`（q/p 0.3–3） |
| `dem.phys.stress_consistency` | analyze | warn | `dem_guard.py stress_match`（Love–Weber vs 壁力） |

### 物理的妥当性の入力ファイル（builtin / script 共通の規約）
- `runs/<n>/thermo.csv`: `dem_check.py ... --export-csv`（`ke_ratio` 列は `--ke-col` と `--e-ref`/`--epot-col` 指定時）。
- `analysis/packing.csv`: `dem_packing.py <dump> --csv`。`analysis/inertial.csv`: `dem_numbers.py inertial ... --csv`。`analysis/qoi.csv`: `dem_triaxial.py ... --out-csv`（安息角など他の QoI 列は `qoi_names` の名前で追記）。
- `analysis/stress_match.csv`（sigma_wall, sigma_lw）、`energy_balance.csv`（w_ext, e_kin, e_elastic, d_fric, d_damp）、`unbalanced_force.csv`（unbalanced_ratio）は粒子/壁データから作る（スクリプト化は未実装）。無ければ `unknown`。
- plausible の範囲（φ・角度・q/p）は経験則。範囲外は物理誤りと断定せず、接触パラメータ・単位・定義を確認する。

## 参考
- Thornton, *Granular Dynamics, Contact Mechanics and Particle System Simulations* (2015)
- GDR MiDi, Eur. Phys. J. E 14, 341 (2004)（慣性数）
- Coetzee, Powder Technol. 310, 104 (2017)（キャリブレーションのレビュー）
- Johnson, *Contact Mechanics* (1985)（Hertz 衝突時間・最大重なり）
- Beverloo et al., Chem. Eng. Sci. 15, 260 (1961)（流量式）
- da Cruz et al., Phys. Rev. E 72, 021309 (2005)（慣性数・剛性数）
