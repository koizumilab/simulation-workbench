# MD: check— 検証手法

## 自動化（V0/V1 と V3/V5 の補助）
判定は結果確認時に実行する（`submit.sh` には入れない）。閾値の既定は `references/type/thresholds.json`、上書きは `--threshold KEY=VALUE` > metadata.yaml `verification.thresholds`。
```bash
uv run python scripts/md_check.py jobs/<job>/runs/<n> [--expect-step N] [--exit-status N] [--threshold KEY=VALUE]   # V0/V1 + failure ブロック
uv run python scripts/md_extract.py runs/<n>/log.prod.lammps -o analysis/verification/thermo_r<n>.csv        # thermo → CSV（.xvg も可）
uv run python scripts/simwb.py concat analysis/verification/thermo_all.csv r1.csv r2.csv                      # extend run の連結（後の run 優先）
uv run python scripts/simwb.py blockavg analysis/verification/thermo_all.csv --col <列番号>                    # V3: t0・SE・g
uv run python scripts/md_ffcheck.py in.min.lmp [--data data.lmp]                                         # 力場の網羅・元素/質量対応（実行前の input ゲートのガード。V レベルの判定ではない。exit 0/1/2）
uv run python scripts/md_guard.py <subcmd> <dir>                                                             # ガードレール個別判定（guardrails.json）
uv run python scripts/md_drift.py nve.csv --t-col Time --e-col TotEng --tunit ps --eunit kcal/mol --natoms N --temp T   # V2: ドリフト
uv run python scripts/md_ensemble.py thermo.csv --temp-col Temp --target-T T --natoms N [--press-col Press --target-P P] # V5: T 揺らぎ
```
- `md_check.py` の出力 `verification:` を job.yaml の `verification: {}` と置換、`failure:` を `runs[-1].failure` に貼る。fail の evidence は `runs[-1].diagnosis` の起点にする。
- 判定対象の記録がない項目は `unknown`（fail にしない）。pass を手で上書きする場合は理由を判断ログに残す。
- 分類の順序: `classify_pbs`（Exit_status・pbs.log: scheduler/resource）→ アプリのログ（software → input → numerical）。複数該当時は最上流の層を `failure` に採る。ログに出ない物理異常（V5）は本スクリプトの対象外。
- 多段（em/nvt/npt/md）は run ディレクトリ内の全ログを検査する。V3 以降の解析対象は production のみ。
- `md_concat.py` は廃止（`simwb.py concat` と機能が同じ。.xvg は `md_extract.py` で CSV 化してから渡す）。

## 閾値（`thresholds.json` のキー）
| キー | 既定 | 使う場所 |
|---|---|---|
| `V1.dangerous_builds_max` | 0 | `md_check.py`: LAMMPS `Dangerous builds` の最大値 |
| `V1.kspace_rel_force_accuracy_max` | 1e-4 | `md_check.py`: `estimated relative force accuracy` の最大値 |
| `V2.energy_drift_kt_per_ns_dof` | 0.01 kT/ns/dof | `md_drift.py`（`--temp` 指定時） |
| `V2.dt_fs_max_unconstrained_h` | 1.0 fs | `md_guard.py h-timestep`: H を含み拘束なしの Δt 上限 |
| `V5.net_charge_abs_max` | 1e-3 e | `md_guard.py net-charge`: 総電荷 |
| `V5.mass_match_rel_tol` | 0.01 | `md_ffcheck.py` / `md_guard.py element-map`: data とポテンシャルファイルの質量の相対差 |
| `V3.n_eff_min` | 50 | `md_ensemble.py`（不足で注意）。V3 手順 3 |
| `V3.msd_loglog_slope_min` / `_max` | 0.9 / 1.1 | `md_msd.py`: 拡散域の傾き |
| `V5.temp_mean_dev_se_max` | 3 SE | `md_ensemble.py`: 平均温度の目標差 |
| `V5.temp_fluct_ratio_tol_floor` / `_n_sigma` | 0.05 / 3 | `md_ensemble.py`: 揺らぎ比の許容 = max(floor, n_sigma/√(2 N_eff)) |
- いずれも経験則・要調整（`source` 参照）。変更は metadata.yaml に書き、理由を README の判断ログに残す。

## 物理的妥当性（全 run 共通の観点）
観点は `references/core/physical-validity.md`、ルールは `guardrails.json` の `md.phys.*`（check ゲート）。LAMMPS の thermo を `md_extract.py runs/<n>/log.prod.lammps --cols ... -o runs/<n>/thermo.csv` で CSV 化して使う（列名は `thermo_style custom` の出力: Temp, Press, PotEng, TotEng, Volume, Density, c_mom[1..3] など。GROMACS の xvg は列名が異なるため要確認）。
| 観点 | ルール | 手段 |
|---|---|---|
| 有限性・定義域 | `md.phys.finite`, `md.phys.positive` | builtin（NaN/Inf、温度・体積・密度 > 0） |
| 桁の妥当性 | `md.phys.density_plausible` | builtin、`V6.density_plausible_min/max` |
| 総運動量 ≈ 0 | `md.phys.momentum_zero` | builtin、`V5.total_momentum_abs_max` |
| NVE のエネルギー保存 | `md.phys.energy_drift` | `md_drift.py`（job.yaml の params: temperature, natoms, ensemble, units が必要） |
| アンサンブル分布 | `md.phys.ensemble_distribution` | `md_ensemble.py`（同上） |
| 等分配・圧力テンソル | `md.phys.equipartition`, `md.phys.pressure_tensor` | manual |
| MSD の拡散域 | `md.msd.diffusive_window`（analyze） | manual（`md_msd.py` の出力を見る） |

## V0 正常終了
| 確認 | LAMMPS | GROMACS |
|---|---|---|
| 終了マーカー | log 末尾 `Total wall time`（`timer timeout` で打切られても出るため最終 thermo Step が目標到達かも見る: `--expect-step`） | `.log` 末尾 `Finished mdrun`（`-maxh` 打切りでも出る。最終時刻が目標か確認） |
| エラー | `ERROR`, `Lost atoms`, `Out of range atoms`, `Bond atoms missing`, `Neighbor list overflow`, `nan`/`inf` | `Fatal error`, `LINCS WARNING`（多発）, `particles moved more than`, `Segmentation` |
| 警告 | `WARNING` の件数と種類（`Dangerous builds`, `Inconsistent image flags`） | `NOTE`/`WARNING`（grompp・mdrun） |
| 出力 | 指定ステップ数に到達、dump/traj フレーム数 | `.xtc/.trr/.edr` フレーム数 |
| 資源 | pbs.log の `job killed: walltime ... exceeded limit`（OpenPBS）→ resource/timeout。walltime 切れは extend で継続 | 同左 |

## V1 反復収束（積分・拘束・最小化）
- エネルギー最小化: 力の最大値が閾値（GROMACS `Fmax < emtol`、LAMMPS `minimize` の停止理由が `energy tolerance`/`force tolerance`、`max iterations` は不合格扱いで検討）。
- 拘束: SHAKE/LINCS の反復警告なし、拘束偏差（`lincs-warnangle`）。
- 近接リスト: `Dangerous builds` ≤ `V1.dangerous_builds_max`（既定 0, LAMMPS）。>0 なら skin/neigh_modify を修正して fix。
- PPPM/PME: 推定誤差が設定精度以内（LAMMPS ログ `estimated relative force accuracy`、`V1.kspace_rel_force_accuracy_max`）。
- 最小化の停止理由（LAMMPS `Stopping criterion = ...`）: `energy tolerance`/`force tolerance` のみ合格。`max iterations`・`max force evaluations`・`linesearch alpha is zero` 等は要確認（機械精度で止まっただけの場合は力の最大値で判断）。
- GROMACS EM: `converged to Fmax < ... in N steps` が合格。`did not converge to Fmax` と `converged to machine precision`（要求 Fmax 未達）は不合格。

## V2 離散化（時間刻み）
- **NVE エネルギー保存**: 本計算と同じ設定で NVE を短時間走らせ、全エネルギーのドリフト（線形フィットの傾き）を `meV/atom/ns` または `kT/ns/自由度` で評価。目安: |drift| < `V2.energy_drift_kt_per_ns_dof`（0.01 kT/ns/dof）、揺らぎ / 運動エネルギー揺らぎ ≪ 1。
- 保存量: NVE が使えない系（熱浴付き本計算）は GROMACS `Conserved-En.`（`gmx energy`）・LAMMPS `econserve`（thermo キーワード、version により要確認）の時系列でドリフトを見る。
- 揺らぎ比 sd(E)/sd(KE) ≪ 1 も併せて見る（`md_drift.py --ke-col`）。
- 力計算の精度（カットオフ打切り・PME/PPPM 精度・Verlet buffer）がドリフトの主因になりうる。Δt だけを疑わない。
- Δt を半分にして QoI が SE 内で一致するか。
- 目安 Δt: 全原子+H 拘束なし 0.5–1 fs、H 結合拘束 2 fs、金属 EAM 1–5 fs、粗視化 10–30 fs。
- MLIP: 外挿域検出（不確かさ指標、extrapolation grade）で予測不能な構造に入っていないか。

## V3 統計収束（中心）
1. **平衡化区間の決定**: T, P, E_pot, 体積/密度, QoI の時系列。`simwb.py blockavg <thermo.dat> --col <QoI列>` で t0（N_eff 最大化）と前半/後半差を確認。t0 以前は解析から除外。
2. **標準誤差**: ブロック平均の SE がプラトー（`blockavg` の表）。プラトーしない → 長さ不足 → extend。ブロック数が 4 未満の長さでは判断しない。
   - 複数 run は `simwb.py concat` で連結してから `blockavg`（run ごとに t0 を取り直さない）。
3. **統計的非効率 g / 自己相関時間 τ**: N_eff = N/g ≥ `V3.n_eff_min`（50）。
4. **独立試行**: seed 違い n 本の平均の SE と、各本の SE の整合（大きく違えば準安定状態・未平衡を疑う）。
5. **アンサンブル分布**: 温度の揺らぎが正準分布と整合（σ_T²/⟨T⟩² = 2/N_dof、N_dof=3N−3−拘束数。`md_ensemble.py`）。運動エネルギー分布の検定（physical_validation パッケージ: Merz & Shirts 2018）。
6. **輸送係数**: MSD の拡散域（log-log 傾き 1）で線形フィット、弾道域を除外（`md_msd.py`: 窓内の log-log 傾き（`V3.msd_loglog_slope_min/max`）・前半/後半の D 差を出力）。MSD は非折返し座標（LAMMPS `xu yu zu`、GROMACS は `-pbc nojump` 済み traj）から。複数の時間原点で平均すること。Green–Kubo は積分のプラトー確認と打ち切り時間の感度。
7. **自由エネルギー**: 窓間の重なり（MBAR overlap matrix）、前後方向の一致（hysteresis）、時間による収束（forward/backward 曲線）。

## V4 系サイズ
- 拡散係数: Yeh–Hummer 補正 `D_∞ = D_PBC + k_B T ξ/(6πηL)`（ξ=2.837297）または複数 L で 1/L 外挿。
- 界面・相転移・欠陥: 箱サイズ掃引。周期像との相互作用（カットオフ < L/2、タンパク質等は最短像距離 > 2×カットオフ）。
- 力学物性: 粒径・転位など構造スケールに対して十分な箱。

## V5 物理整合
- 総運動量 ≈ 0（並進ドリフト「flying ice cube」: Berendsen 熱浴の長時間使用に注意）。
- 等分配: 各自由度・各分子種の温度が一致（溶質/溶媒で別熱浴を検討）。
- 運動量: LAMMPS `compute momentum`（production テンプレートの thermo に `c_mom[1..3]`）、GROMACS は `comm-mode` と `nstcomm` を確認。
- 圧力テンソルの対角成分の一致（等方系）、非対角平均 ≈ 0（平衡時）。
- 密度・体積が NPT で目標圧力に整合。
- 熱浴/圧力浴アルゴリズムが正しいアンサンブルを生成（Berendsen は本計算に使わない）。`md_ensemble.py` で T 揺らぎ比を確認（Berendsen は 1 未満になる）。
- 圧力の平均は揺らぎが大きい（数百 bar）ので、目標との差は SE（g 補正）で判断する。

## ポテンシャルの妥当性（V5/V6）
ガードレール `md.potential.*`・`md.mlip.*`（`guardrails.json`）。QoI の信頼性はポテンシャルの適用性で頭打ちになる。
- **記録**（V5）: 出典・version・適用範囲（T/P/相）が system にあり、条件が範囲内（`md.potential.provenance` / `valid_range`）。範囲外の使用は結果に注記するか別ポテンシャルで再計算。
- **構成整合**（input ゲートのガード `md_ffcheck.py`。V の判定ではない）: 全タイプ対の pair_coeff、setfl/Tersoff/SW/ReaxFF の元素・質量対応、未定義の bond/angle 型。
- **転移性ベンチマーク**（V6、`md.potential.benchmark`）: 格子定数・凝集エネルギー・弾性定数・空孔形成エネルギー・融点・密度・RDF のうち QoI に近いものを参照値（実験・DFT、出典付き）と比較。許容は aim の tolerance か文献の誤差幅。
- **短距離反発**: 高エネルギー衝突では対ポテンシャルの近距離挙動（ZBL 接続）を確認。
- **MLIP**（`md.mlip.extrapolation`）: 外挿指標（不確かさ・extrapolation grade）の時系列で予測不能な構造に入っていない、学習データ範囲、テスト誤差（エネルギー meV/atom、力 meV/Å）、少数構造の DFT 照合。
- **電荷モデル**: 固定電荷は総電荷 0（`md.charge.neutral`）、QEq・分極は電荷分布が物理的か。

## V6 検証（validation）
- 密度、蒸発熱、RDF（中性子/X 線）、拡散係数、粘度、弾性定数、融点、格子定数を実験または DFT と比較。
- 力場の適用範囲（温度・圧力・組成）外で使っていないか。
- MLIP: テストセット誤差（エネルギー meV/atom、力 meV/Å）と、DFT で検証した少数構造との比較。

## V7 再現性
- seed・LAMMPS/GROMACS の version（`system.code.version`）・MPI ランク数・SIMD/GPU 設定・単精度/倍精度（GROMACS `-DGMX_DOUBLE`）を job.yaml/README に記録（`environment.yaml` と一致）。バックエンド（CPU/GPU/KOKKOS）・並列数が違うと軌跡は分岐する。V7 は統計量（平均・SE）で比べ、NVE ドリフトなど短時間の数値は精度（mixed/double）ごとに閾値を見る。version が違えば別 exp。
- MD はカオス的で軌道は並列数で分岐する → 軌道の一致ではなく、平均量が SE 内で一致することを確認。seed と並列構成を記録。

## 失敗パターン
`failure` の層・category・action は `references/core/failures.md`。`md_check.py` が自動で付けるものに「自動」と記す。action は既定で、人が確認して変えてよい。

| 症状 | 原因 | failure（category / subcategory） | action | 対処 |
|---|---|---|---|---|
| pbs.log に `walltime ... exceeded limit`（自動） | walltime 不足 | resource / timeout | extend | restart から継続。`-maxh`/`timer timeout` を walltime 内に設定 |
| pbs.log にメモリ超過・`Cgroup mem limit exceeded` | mem 指定不足・系が大きい | resource / memory | fix-resources | mem を増やす（`Killed` のみは要確認） |
| Exit_status < 0 | PBS 起動失敗 | scheduler / launch | rerun | 資源指定・ノードを確認 |
| `Segmentation fault`（自動） | コードの異常終了 | software / crash | report | 最小入力で再現・version を確認 |
| `Cannot open`/`No such file`（自動） | 入力・ポテンシャル・restart の不在 | input / missing_file | fix-input | パス・`submit.sh` のコピー漏れを確認 |
| LAMMPS `Unknown command`/`Illegal ... command`（自動） | 入力の構文エラー | input / syntax | fix-input | 該当コマンドを修正 |
| `Neighbor list overflow`（LAMMPS、自動・要確認） | `neigh_modify one` 不足・過密 | input / parameter | fix-input | `neigh_modify one/page`↑、重なりを確認 |
| 開始直後に爆発（T・E が急上昇、`Lost atoms`、自動） | 重なり・最小化不足・Δt 過大 | numerical / instability | fix-input | 最小化強化、小 Δt で予備緩和、構築の tolerance 拡大 |
| `Lost atoms` / `Out of range atoms` / `Bond atoms missing`（LAMMPS、自動） | 爆発・重なり・拘束破れ | numerical / instability | fix-input | 直前の thermo で T・E を確認、最小化強化、Δt↓、`run N every` で早期検出 |
| thermo/ログに `nan`/`inf`（自動） | 爆発の帰結・不正な入力値 | numerical / nan | fix-input | 最初に出た step・変数を特定 |
| `particles moved more than`（GROMACS、自動） | 爆発 | numerical / instability | fix-input | 構造の重なりを `gmx check`/可視化で確認、Δt↓ |
| `LINCS WARNING`（GROMACS、自動）/ LINCS・SHAKE 警告多発 | Δt 過大・最小化不足・トポロジ誤り・NPT 初期の急膨張 | numerical / instability | fix-input | EM 再実行、Δt↓、tau-p↑、`constraints` 確認 |
| `Dangerous builds` > `V1.dangerous_builds_max`（LAMMPS、自動） | skin 不足・Δt 過大・高速粒子 | numerical / instability | fix-input | `neighbor` skin↑、`neigh_modify every 1 delay 0 check yes`、Δt↓ |
| 最小化が `max iterations` 等で停止 / GROMACS `did not converge to Fmax`（自動） | 最小化不足・初期構造の重なり | numerical / nonconvergence | fix-input | 反復数↑、初期構造の緩和 |
| kspace 精度が `V1.kspace_rel_force_accuracy_max` 超（自動） | PPPM/PME 精度設定が粗い | input / parameter | fix-input | `kspace_modify` の精度↑ |
| 終了マーカーなし・最終 Step が目標未達（自動） | 打切り（timer/`-maxh`）か異常終了 | unknown | report | pbs.log・ログ末尾を確認。打切りなら extend |
| 密度が目標から乖離・発散 | 圧力浴の時定数・圧縮率設定誤り | numerical / divergence（または physical / nonphysical） | fix-input | τ_P↑、compressibility 確認、NVT→NPT 段階化 |
| NPT で箱が異常に膨張/収縮 | 圧力浴の時定数小、力場・組成誤り、初期密度の乖離 | physical / nonphysical | redesign | NVT→NPT 段階化、tau-p↑、密度の参照値と比較 |
| 温度が設定と異なる | 熱浴結合・拘束自由度の数え間違い | input / parameter | fix-input | 自由度補正（compute temp の dof）、熱浴の対象 |
| NVE でエネルギーがドリフト（`V2.energy_drift_kt_per_ns_dof` 超） | Δt 過大・力の打切り不連続・PPPM 精度不足・Verlet buffer | physical / conservation | redesign | カットオフを switch/shift、kspace 精度↑、Δt↓ |
| 温度揺らぎが小さい（`V5.temp_fluct_ratio_*` 外） | Berendsen 熱浴 | physical / nonphysical | redesign | v-rescale/Nosé–Hoover/Langevin に変更（本計算から再実行） |
| flying ice cube（並進・回転への KE 集中） | Berendsen 長時間、運動量除去なし | physical / nonphysical | redesign | 熱浴変更、`fix momentum`/`comm-mode` |
| 平均量がドリフト | 未平衡・相転移・ゆっくりした緩和 | （V3 fail。層は原因次第） | extend | extend、平衡化区間を延長 |
| seed 間で大きく異なる | 準安定状態のトラップ | physical / nonphysical（要確認） | redesign | 試行数増、増強サンプリング、初期構造の多様化 |
| MSD が拡散域に入らない（log-log 傾きが閾値外） | 短い・ガラス状・溶質が動かない | （V3 fail） | extend | 長時間化、傾き 1 の窓が無ければ D を報告しない |

## 参考
- Grossfield et al., LiveCoMS 1, 5067 (2019); Chodera, JCTC 12, 1799 (2016)
- Merz & Shirts, PLoS ONE 13, e0202764 (2018)（physical_validation）
- Yeh & Hummer, J. Phys. Chem. B 108, 15873 (2004)
