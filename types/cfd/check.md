# CFD: check— 検証手法

自動化: `scripts/cfd_check.py`（V0/V1）、`cfd_steady.py`（V1 モニタ定常）、`cfd_grid.py`＋`simwb.py gci`（V2）、`cfd_mesh.py`（V2 格子品質・V5 y+）、`cfd_extract.py`＋`simwb.py blockavg`（V3）、`cfd_strouhal.py`（V3 St）、`cfd_balance.py --kind mass|energy`（V5）、`cfd_thermal.py`（熱）、`cfd_guard.py`（`guardrails.json` のゲート規則）。
- 全スクリプトは simcheck 規約: stdout は job.yaml に貼れる `verification:` YAML（fail 時は `failure:` ブロック）、exit 0=fail なし / 1=fail / 2=入力不正。判定は結果確認時に逐次実行（ジョブには入れない）。
- 閾値は `references/type/thresholds.json` のキー（`V1.residual_decline_min` など）。上書き: `--threshold KEY=VALUE` > metadata.yaml `verification.thresholds` > 既定。evidence に使った閾値と由来が出る。
- `cfd_check.py` の FLOW-3D は `--code flow3d --log <メッセージファイル> [--pattern KEY=REGEX]`。パターンの既定は `cfd_patterns.py`（**全て要確認・未設定の項目は unknown**）。ログ文言・ファイル名は FLOW-3D の version 依存。実ログで確認したパターンには version を併記して登録する。

## V0 正常終了
```bash
uv run python scripts/cfd_check.py jobs/<job>/runs/<n>     # log.* / *.log を走査（pbs.log 除く）。Exit_status と pbs.log を先に分類（scheduler/resource）
```
- OpenFOAM: log 末尾 `End`（その後に `Finalising parallel run` が続くことがある）、`--> FOAM FATAL ERROR` / `--> FOAM FATAL IO ERROR`、`Floating point exception`（sigFpe 有効時の FPE。`sigFpe : Enabling floating point exception trapping` は起動時の通知で**エラーではない**）、`Segmentation fault`、Open MPI の `MPI_ABORT was invoked` / `mpirun detected that one or more processes exited with non-zero status`。
- FLOW-3D: **要確認**。V0 は (1) 正常終了マーカー（`complete` パターン）、(2) 致命エラー（`fatal`）、(3) NaN/Inf（`nan`）。`complete` が未設定なら V0 は `unknown`（pass にしない）。TODO: 実ログで正常終了時に出る行・異常終了時の行・ライセンス失敗の文面を確認し、`cfd_patterns.py` か `--patterns-file` に登録。
- Fluent: `Error:`, `Divergence detected in AMG solver: <変数>`, `floating point exception`。終了マーカーは version・journal 依存のため V0 は「エラーなし＋要求反復/時刻到達」で判断（要確認）。
- walltime 切れ: PBS の Exit_status と stderr（`pbs.md`）。ログが `End` なしで途切れていれば途中終了。
- endTime（定常は最大反復）に到達、最終時刻ディレクトリの存在、`reconstructPar` 完了、出力（postProcessing の `.dat`）が末尾まで書かれている。

## V1 反復収束
- **定常**: 全方程式の初期残差が 3–4 桁以上低下（`cfd_check.py` は初期 5 ステップの最大値→最終値が `V1.residual_decline_min`（3 桁）以上、または最終値 ≤ `V1.residual_final_max`（1e-5。温度/エネルギーは `V1.energy_residual_final_max`）。いずれも目安）**かつ** QoI モニタが定常。残差だけで判定しない。
  - モニタ: `uv run python scripts/cfd_steady.py jobs/<job>/runs/<n>/postProcessing/forceCoeffs1/0/coefficient.dat --col Cd --tol <QoI の tolerance>`（末尾 20% の peak-to-peak とドリフトが tol の 1/10 以下）。
  - OpenFOAM の `residualControl` 到達で出る `SIMPLE solution converged in N iterations` は残差基準のみ。到達しても QoI は別途確認。Fluent の既定収束判定（`solution is converged`、既定の残差基準は緩い）も同様。
  - 正規化の定義はコード依存: OpenFOAM は初期残差（正規化済み、反復前の値）、Fluent は scaled residual（初期反復で正規化）。値の絶対比較をコード間でしない。
- **非定常**: 各時間ステップ内の外部反復（PIMPLE の nOuterCorrectors/residualControl、Fluent の iterations/time step）で残差が 2–3 桁低下。`cfd_check.py` は線形ソルバの反復上限到達（`No Iterations` ≥ `--maxiter`）・`V1.cfl_max` 超過（既定は判定しない）・bounding 多発（`V1.bounding_late_frac`）を fail にする（初期残差は参考表示のみ）。
- **連続の式**: `time step continuity errors : sum local = …, global = …, cumulative = …` の cumulative が小さく増加し続けない。
- **bounding**: `bounding k, min: …` の k, ε/ω, 温度が後半で多発しない（初期を除く）。
- **FLOW-3D の時間刻み（V1。パターンは要確認）**: メッセージファイルの 1 ステップ行（`step_line`: 名前付きグループ cycle/time/dt）から dt の履歴を取り、`dt_last/dt_max < V1.dt_collapse_ratio` を numerical/instability、圧力反復の非収束メッセージ（`pressure_nonconv`）の頻度 > `V1.pressure_nonconv_frac` を numerical/nonconvergence にする。dt を縮めている要因（移流の安定性・拡散・表面張力・圧力反復の非収束など）は `dt_limit` パターンの内訳で表示（判定しない）。TODO: step_line・制限要因・非収束メッセージの実文面。
- **Courant 数**: `Courant Number mean: … max: …`。陽的/LES は max ≤ 1 を目安、PISO は max ≲ 1、大 Δt の PIMPLE は外部反復で収束を確認。
- 残差が振動して下がらない → 物理的非定常性（渦放出）の可能性 → 非定常計算に切替を検討（設計変更 = redesign）。周期的な振動は `cfd_strouhal.py` で周波数を確認。

## V2 離散化収束（格子・時間刻み）
- **格子 3 水準 GCI（Celik et al. 2008）**:
  ```bash
  uv run python scripts/cfd_grid.py --cells N_coarse N_med N_fine --dim 3 --phi φc φm φf   # h=(V/N)^{1/d}, r, gci コマンドを出力
  uv run python scripts/simwb.py gci --phi f1 f2 f3 --h h1 h2 h3 --p-theory 2
  ```
  - r ≥ 1.3。観測次数 p が理論（2）付近、漸近域指標 ≈ 1、収束比 R が 0<R<1（単調）。振動収束時は外挿せず振れ幅を不確かさに。
  - 局所量（壁面せん断・再付着点）は積分量（Cd）より収束が遅い。QoI ごとに GCI。
  - 非構造/境界層格子で一様細分化できない場合は h=(V/N)^{1/d} を使い、r の不揃いを記録（`cfd_grid.py` が警告）。
  - 壁処理は水準間で揃える（y+ を水準間で変えると別モデルを比べることになる）。低 Re 型なら全水準で y+≈1 を維持し、壁垂直方向の細分化は別の格子水準として扱う。
- **時間刻み**: Δt を 1/2 にして平均 QoI・St 数の差 < tolerance。CFL の最大値と分布。
- **スキーム次数**: 1 次風上を使っていないか（数値粘性で過度に安定・不正確）。2 次と 1 次の QoI 差も記録。
- **LES の解像度**: 解像乱流エネルギー比 > 80%（Pope）、壁面解像 LES は Δx+≈50–100, Δz+≈15–40, y+<1（文献により幅がある目安。要確認）、SGS 粘性比 ν_sgs/ν。LES の「格子収束」は SGS モデルと格子が一体なので RANS の GCI と意味が異なる（解像度指標＋複数格子での統計量の比較）。
- **定常の初期値依存**: 異なる初期条件（一様場 / 粗格子写像）から同じ解に収束するか（ヒステリシス・多重解の確認）。

## V3 統計収束（非定常の平均量）
```bash
uv run python scripts/cfd_extract.py jobs/<job>/runs/<n>/postProcessing/forceCoeffs1/0/coefficient.dat --col Cd -o analysis/verification/cd.csv
uv run python scripts/simwb.py blockavg analysis/verification/cd.csv --col 1 --tol <tol>
uv run python scripts/cfd_strouhal.py <coefficient.dat> --col Cl --L <L> --U <U> --tmin <t0>   # St と窓内の周期数
```
- 過渡の除去: QoI 時系列の平衡化検出（`simwb.py blockavg`）。少なくとも数 FTT（流通時間 L/U）を捨てる。fieldAverage の開始時刻 `timeStart` と一致させる。
- 平均化時間: ブロック平均 SE < tolerance、平均の時間履歴（running average）がプラトー。周期流は整数周期で平均（窓内の周期数 ≥ 10 を目安）。
- 2 次統計（RMS、レイノルズ応力）は 1 次（平均）より長い平均化が必要。2 次統計のモニタ点（probes）での時系列でも SE を評価。
- スペクトル: 卓越周波数（St）の分解能 Δf = 1/T_sample が十分。
- 空間平均（均質方向・スパン方向）を併用すると実効サンプルが増える。

## V4 領域・境界
- 上流/下流/側方の距離（例: 外部流で上流 10–20L, 下流 20–30L、ブロッケージ比 < 5%。数値は目安で QoI 感度で決める）を変えて QoI 不変。
- 入口乱流条件（k, ω; `scripts/cfd_turb.py` で見積もり）・出口条件（逆流）の感度。周期方向の長さ（LES のスパン方向は 2 点相関が 0 に落ちる長さ）。
- 入口の発達長さ: 発達流の入口プロファイルが必要な場合は precursor/mapped 境界または十分な助走区間。
- 2D と 3D の差（2D で 3 次元的な渦放出を代表できるか）。
- 出口付近のスポンジ/対流出口（`advective`）の影響の有無。

## V5 物理整合
- **質量収支**: 入口流量 − 出口流量 ≈ 0（`V5.mass_balance_rel`）。
  ```bash
  uv run python scripts/cfd_balance.py --kind mass postProcessing/inletFlow/0/surfaceFieldValue.dat:1 postProcessing/outletFlow/0/surfaceFieldValue.dat:1
  ```
  OpenFOAM の phi は流入が負・流出が正（全境界の和が 0）。`controlDict` 雛形に `inletFlow`/`outletFlow` を用意。
- **運動量・力**: 圧力積分 + 摩擦 = 制御体積の運動量収支（手計算または `patchIntegrate`/`surfaceFieldValue` で）。
- **エネルギー収支**: 定常熱伝達は熱流入 = 熱流出。`uv run python scripts/cfd_balance.py --kind energy <流入.dat:col> <流出.dat:col> ...`（閾値 `V5.energy_balance_rel`）。非定常・相変化は下の「熱流体の検証」。
- **y+ 事後確認**: `yPlus` 出力（`#includeFunc yPlus` または `postProcess -func yPlus`）を `uv run python scripts/cfd_mesh.py log.yPlus --wall lowre|wallfn|auto`（`V5.yplus_*`）。予測と実測が 2 倍以上ずれたら境界層格子を再生成。
- 物理的範囲: 負の k・温度・密度なし、マッハ数が非圧縮仮定の範囲（Ma < 0.3）。
- 対称形状・条件で解が対称（対称性の破れが物理的か数値的か）。
- 壁面の力の分解（圧力 + 粘性）の符号と大きさが物理的（例: 鈍頭物体で圧力抗力が支配）。

## 物理的妥当性（全 sim 共通の観点: `core/references/physical-validity.md`。ガードレール `cfd.phys.*`）
- 入力: ソルバの後処理で `runs/<n>/phys/` に CSV を出す（時刻列 + 下の列。TODO: FLOW-3D/OpenFOAM/Fluent での書き出し手順）。
  | ファイル | 列 |
  |---|---|
  | `field_ranges.csv` | T_min, T_max, rho_min, k_min, mu_min, tke_min, omega_min, epsilon_min, liquid_fraction_min, liquid_fraction_max（全セルの最小/最大） |
  | `balance_mass.csv` | inflow, outflow, storage_rate（符号: 流入・流出とも正の大きさ。R = inflow − outflow − storage_rate） |
  | `balance_energy.csv` | heat_in（ηP）, heat_loss（対流・放射）, storage_rate（顕熱）, latent_rate, evaporation_loss |
  | `numbers.csv` | Ma_max, Re, Pe, Ra（代表値の時系列） |
  | `melt_pool.csv` / `nusselt.csv` | depth, width, length / Nu |
- 温度 > 0 K・密度 > 0・k/ω/ε ≥ 0・液相率 ∈ [0,1]・有限性（NaN/Inf なし）→ `phys.range|nonneg|finite`。許容は `V5.fraction_range_tol`。
- 蒸発モデル無しの最高温度が沸点（`system.fluid.boiling_point`）を `V5.boiling_overshoot_rel` 以上超えたら、物理モデルの欠落（蒸発・反跳圧）を疑う。
- 質量・エネルギー収支 → `phys.balance`（`cfd_balance.py` は境界フラックスの時系列ファイルを直接渡す CLI。同じ閾値 `V5.mass_balance_rel` / `V5.energy_balance_rel`）。
- 領域: 非圧縮なら Ma < `V5.mach_incompressible_max`（0.3）。Re・Pe・Ra で層流/乱流・移流/拡散支配が想定と合うか（`cfd_thermal.py numbers`）。
- 桁: 溶融池寸法（`V5.melt_pool_size_min/max`）・Nu（`V5.nusselt_min/max`）。範囲は目安で材料・プロセスごとに要調整。
- 対称性・熱流束の向き（第二法則）は手動確認。y+ と壁処理、残差 + モニタ定常は既存の `cfd_mesh.py` / `cfd_check.py` / `cfd_steady.py`。

## V6 検証（validation）
- ベンチマーク: 蓋駆動キャビティ（Ghia, Ghia & Shin 1982）、後方ステップ（Driver & Seegmiller 1985; Le, Moin & Kim 1997）、円柱周り（Cd, St vs Re）、平板境界層（Blasius / 対数則）、チャネル流 DNS（Moser, Kim & Mansour 1999）、NASA TMR（乱流モデル検証ケース）。文献値は原典から取得し、ケースの Re・参照量を揃える。
- 実験: 同じ位置・同じ量（平均速度・RMS・圧力係数・Nu）で比較。実験の不確かさを併記。
- V&V 20: 比較誤差 E = S − D と検証不確かさ u_val = √(u_num² + u_input² + u_D²) を比べ、|E| ≫ u_val ならモデル誤差。
- 乱流モデル選択: 同一格子で複数モデル（SST, SA 等）の差を「モデル形式の不確かさ」の目安として記録（calibration exp）。

## 熱流体の検証（伝熱・相変化・溶融池）
### 熱的時間刻み制約
- 拡散数 `Fo = αΔt/Δx²`（α = k/(ρ cp)）。陽的に拡散を扱う場合の安定限界は 1 次元 FTCS で 1/2、d 次元で 1/(2d)（`V1.diffusion_number_max` を dim で割る。`cfd_thermal.py numbers --dt --dx --dim` が判定）。陰的でも精度のため Fo ≫ 1 は避ける（要 Δt 感度確認）。
- 移流 `Co = UΔt/Δx`、熱源通過時間 `D_beam/V_scan` に対して Δt が十分小さい（目安: 通過時間の数十分の 1 以下。経験則・要確認）。
- 表面張力の毛管波制約: `Δt < sqrt(ρ_avg Δx³ / (2π σ))`（Brackbill et al. 1992）。溶融池（σ 大・Δx 小）で厳しくなる。
- 相変化: 潜熱放出で温度が固相線–液相線の狭い範囲に張り付く。Δt と Δx を変えて融点付近の温度・液相率の挙動を確認。
### 熱境界層の格子解像
- y+（速度）とは別に、温度場の第 1 セルを δ_T に対して評価。層流: `δ_T/δ ≈ Pr^{-1/3}`（Pr ≳ 0.6。液体金属は Pr ≪ 1 で δ_T > δ となり、熱側の方が粗くてよい/温度勾配が緩い）。自然対流: `δ_T/L ~ Ra^{-1/4}`。壁熱流束（Nu）の収束は第 1 セルに敏感。`cfd_thermal.py numbers` が目安を出す（桁の見積もり）。
- 溶融池: 代表長さはビーム半径・溶融池深さ。セル数/半径を格子収束 exp で決める（目安値は書かない）。
### 無次元数（`cfd_thermal.py numbers`）
`Pr = μcp/k`、`Pe = UL/α`、`Ra = gβΔT L³/(να)`（`Gr = Ra/Pr`）、`Ste = cpΔT/L_f`、`Ma = |dσ/dT| ΔT L/(μα)`。Pe ≫ 1 なら移流支配、Ma/Ra が大きければ Marangoni/浮力対流が溶融池形状を支配（Marangoni の dσ/dT の符号は合金・表面活性元素で反転しうる）。
### 相変化・溶融池の物理
- エンタルピー法: 液相率 f_l を固相線–液相線間で（線形などと）仮定。mushy zone では運動量に Darcy 型の減衰を入れる実装が多い。f_l(T) の仮定と mushy の扱いを記録（コードの選択は TODO）。
- 潜熱は見かけの比熱として効く。潜熱を落とすと溶融池寸法・凝固時間がずれる。
- 熱源: エネルギー吸収率 η（入熱 = ηP）は不確かさ大。キーホール（蒸発・反跳圧）が出る条件では吸収が変わるので、η を固定した結果の適用範囲を記録。
### 熱流体の V2–V6
| Lv | 内容 |
|---|---|
| V2 | 最高温度・溶融池寸法（深さ/幅/長さ）・冷却速度の格子 3 水準 GCI（`cfd_grid.py` → `simwb.py gci`）、Δt 感度。冷却速度・G は局所量で遅い。非単調なら外挿しない |
| V3 | 溶融池が準定常に達した後の寸法の時間変動（`cfd_steady.py`）。乱流（RANS/LES）を使う場合のみ時間平均の SE |
| V5 | **エネルギー収支: 入熱（ηP）= 蓄熱（顕熱 + 潜熱）+ 放熱（対流・放射）+ 蒸発損失（+ 基板への伝導が領域外に出る分）**。`cfd_balance.py --kind energy`（閾値 `V5.energy_balance_rel`）。FLOW-3D の収支ログ項目は TODO（実ファイルで確認）。温度が物理範囲内（固相線以下で凝固、沸点を大きく超えない） |
| V6 | ベンチマーク（下）、実験の溶融池断面寸法・熱電対 |
| V7 | 並列数・version・バックエンド（CPU/GPU）で最高温度・溶融池寸法が許容内で一致 |
### ベンチマーク（文献値は原典で確認してから使う）
- **差温キャビティの自然対流**（de Vahl Davis 1983, Int. J. Numer. Methods Fluids 3, 249）: 正方形、Pr=0.71、Ra=10³–10⁶。平均 Nu の参照: 1.118 (10³), 2.243 (10⁴), 4.519 (10⁵), 8.800 (10⁶)。最大速度などは原典で確認。
- **Stefan 問題（1 相融解、Neumann 解）**: 初期 T_m の半無限固体、壁を T_w>T_m に固定。界面位置 `s(t) = 2λ√(αt)`（α は液相）、`λ e^{λ²} erf(λ) = Ste/√π`、`Ste = cp(T_w−T_m)/L_f`。潜熱・界面位置の検証。
- **Rosenthal 解（移動点熱源、半無限体）**: `T − T_0 = Q/(2πkR) · exp(−V(R+ξ)/(2α))`、`ξ = x − Vt`（熱源とともに動く座標）、`R = √(ξ²+y²+z²)`、`Q = ηP`。定常な準定常温度場の参照。点熱源で熱源近傍は発散・物性一定・潜熱/対流なしの仮定なので、熱源から離れた位置の温度・冷却速度で比較する（溶融池内部の検証には使えない）。

## V7 再現性
- 並列分割数の違いによる差（反復法の収束許容差内）。非定常乱流は軌道が分岐するので平均量で比較（統計誤差の範囲内か）。
- 同じ入力で再実行（定常は許容差内で一致）。コードの version（`system.code.version`）・コンパイラ・MPI の version を job.yaml に記録（`WM_PROJECT_VERSION`、Fluent の release、FLOW-3D の solver version）。GPU ソルバーと CPU ソルバーの差は結果に出得る（要確認）。

## 失敗パターン（failure の分類。層と action の定義は `core/references/failures.md`）
| 症状 | 原因 | category / subcategory | action | 対処 |
|---|---|---|---|---|
| walltime 超過・ログ途切れ | 実行時間不足 | resource / timeout | extend | 再開データ/最終時刻から継続 |
| メモリ超過・OOM | 格子過大・並列不足 | resource / memory | fix-resources | mem・ncpus 増 |
| ライセンス取得失敗（FLOW-3D/Fluent） | ライセンスサーバの空き不足 | resource / license | rerun | 空きを確認して再投入 |
| segfault・MPI abort | ソルバ/MPI の異常 | software / crash, mpi_abort | report | 最初に落ちた rank のログ |
| 入力ファイルが開けない | パス・生成漏れ | input / missing_file | fix-input | 生成漏れを確認 |
| 辞書・prepin の構文/値エラー | キー欠落・単位の誤り | input / syntax, parameter | fix-input | 実ログのエラー行 |
| 発散（FPE、残差急増） | Δt/CFL 過大、格子品質、BC 不整合 | numerical / divergence | fix-input（繰り返すなら redesign） | Δt↓、緩和↓、1 次で初期化、格子修正 |
| 残差が下がらない（定常） | 物理的非定常、緩和不足、悪い格子 | numerical / nonconvergence | fix-input | 非定常化、緩和調整、格子改善 |
| 線形ソルバが maxIter 到達 | 格子品質・圧力基準なし | numerical / nonconvergence | fix-input | 閉領域は `pRefCell/pRefValue`、non-orth 補正 |
| Co/拡散数超過、bounding 多発 | 刻み過大、初期値 | numerical / instability | fix-input | dt↓、`cfd_turb.py` で初期値、制限付きスキーム |
| FLOW-3D の dt 崩壊・圧力反復非収束 | 安定性限界・格子/物性の急変・熱源が急峻 | numerical / instability, nonconvergence | fix-input（離散化起因なら redesign） | 制限要因を特定、格子/dt 上限/物性の滑らかさ |
| NaN/Inf | 発散・物性の範囲外 | numerical / nan | fix-input | 最初に出た step・変数を特定 |
| 質量・エネルギー収支が合わない | 収束不足・出口逆流・BC・潜熱/放射/蒸発項の欠落 | physical / conservation | redesign | 収支の項を見直し |
| y+ が範囲外・格子品質不良 | 第 1 セル高さの見積もり誤り | input / parameter | fix-input | `cfd_yplus.py` で再見積もり、再メッシュ |
| 平均が run ごとに違う | 統計サンプル不足 | （V3 fail は physical に当たらない。`unknown`/report） | extend | t0 を後ろへ、延長 |
| 並列で結果が変わる | 分割境界の収束不足 | （V7）許容内なら pass | — | 残差・許容差を詰める |
- V1 の線形ソルバ/統計に由来する fail の分類は上表を出発点にし、人が確認して確定。`cfd_check.py` が出す failure は「最も上流の層」の 1 つ。

## 参考
- Celik et al., J. Fluids Eng. 130, 078001 (2008)
- ASME V&V 20-2009
- Roache (1998); Pope, *Turbulent Flows* (2000)
- NASA Turbulence Modeling Resource（turbmodels.larc.nasa.gov）
- de Vahl Davis, Int. J. Numer. Methods Fluids 3, 249 (1983); Brackbill, Kothe & Zemach, J. Comput. Phys. 100, 335 (1992); Rosenthal (1946)
