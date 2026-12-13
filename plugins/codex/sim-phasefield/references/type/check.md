# Phase Field: check— 検証手法

スクリプト（プラグインルート基準）: `scripts/pf_check.py`（V0/V1/V5 の自動判定。MOOSE・MICRESS）, `scripts/pf_scheil.py`（V5 相分率の Scheil/てこ比較・表の CSV 化）, `scripts/pf_fit.py`（tanh フィット・粗大化指数）, `scripts/pf_params.py`（換算・Δt 上限・界面点数/Δt 余裕の判定）, `scripts/pf_common.py`/`pf_patterns.py`（共通・ログ文言パターン）。V2–V4 の水準比較は `scripts/simwb.py conv|gci|blockavg|concat`。閾値は `references/type/thresholds.json` のキー名（`V5.mass_rel` 等）で参照し、`--threshold KEY=VALUE` か metadata.yaml `verification.thresholds` で上書き。判定は結果確認時に実行（`submit.sh` に入れない）。

## ガードレール（`guardrails.json`）
ゲートで機械的に止める/警告するルール（error = 止める・waiver で理由付き解除のみ、warn = 記録して続行）。判定は `scripts/pf_guard.py <subcmd> <dir>`（exit 0=pass・該当なし含む / 1=fail / 2=unknown・入力不正）。汎用の物理的妥当性（F 単調・組成保存・φ 範囲・相分率和・桁）は core の builtin `phys.*`（実装待ち。旧 `pf_guard.py energy|mass` は統合確認まで残置）。PF 固有（TDB 網羅・相ペア・異方性・核半径・Scheil 等）は script。元素集合は `elements.json`、.dri のキーワードは未確認のため `--dri-patterns` で差し替え。manual は人が確認して ack を記録。

| id | gate | severity | 判定 |
|---|---|---|---|
| pf.interface.cells | input | error | script `cells` |
| pf.dt.diffusion | input | error | script `dt-diffusion` |
| pf.dt.margin | input | warn | script `dt-margin` |
| pf.thermo.recorded | input | error | script `thermo-recorded` |
| pf.thermo.coverage | input | error | script `tdb-coverage` |
| pf.interaction.coverage | input | error | script `interaction-coverage` |
| pf.thermo.tdb_range | input | warn | script `tdb-range` |
| pf.thermo.linearization_range | input | warn | script `linearization` |
| pf.solidus.reach | design | warn | script `solidus` |
| pf.anisotropy.stiffness | input | error | script `anisotropy` |
| pf.nucleus.radius | input | warn | script `nucleus-radius` |
| pf.domain.size | design | warn | script `domain` |
| pf.domain.diffusion | design | warn | script `domain-diffusion` |
| pf.elements.conditions | design | warn | script `elements` |
| pf.thermal.record | input | error | script `thermal-record` |
| pf.thermal.grid_ratio | input | warn | script `thermal-ratio` |
| pf.thermal.upstream | input | error | script `thermal-upstream` |
| pf.thermal.frozen_applicability | design | warn | script `frozen` |
| pf.thermal.consistency | input | error | manual |
| pf.thermal.supercooling | input | warn | manual |
| pf.thermal.domain_cut | design | warn | manual |
| pf.kinetics.mobility_validity | input | warn | manual |
| pf.model.dimension_reason | design | warn | manual |
| pf.energy.monotone | check | error | builtin `phys.monotone`（tol: `V5.energy_increase_rel`） |
| pf.mass.conservation | check | error | builtin `phys.balance`（tol: `V5.mass_rel`） |
| pf.phi.range | check | warn | builtin `phys.range`（tol: `V5.phi_bounds_tol`） |
| pf.composition.nonneg | check | error | builtin `phys.nonneg`（tol: `V5.composition_negative_tol`） |
| pf.phasefraction.sum | check | error | builtin `phys.sum_to`（tol: `V5.sum_to_tol`） |
| pf.microstructure.plausible | analyze | warn | builtin `phys.plausible`（tol: `-`） |
| pf.fs.scheil | check | warn | script `scheil` |
- 判定に使う値の記録先: metadata.yaml `system`（`free_energy.coupling/thermodynamic_database/database_hash/linearization_range{t_min,t_max,c_min,c_max}`, `temperature_field.{mode,t_start,t_end,file,file_hash,thermal_grid_dx,interp_space,interp_time,thermal_source,frozen_basis}`）と job.yaml `params`（`interface_width_cells, dx, dt_margin, domain_width, arm_spacing_estimate`）。キー名は exp 内で一意に（PyYAML なしの簡易読み込みのため）。

## 自動判定の入口
```bash
# job ディレクトリで。出力 YAML を job.yaml の verification に貼る（終了後に実行。fail 時は failure: ブロックも出る → runs[-1].failure）
uv run python scripts/pf_check.py runs/1 --t-end <end_time> [--code micress] [--patterns pf_patterns_micress.json] [--energy-col total_F --mass-col total_c]
uv run python scripts/pf_scheil.py runs/1 --csv runs/1/table.csv --T-col T --fs-col fs --tm <Tm> --k <k> --ml=<ml> --c0 <c0> [--te <Te>]
```
- 判定できないレベルは verdict `unknown`（evidence に不足を書く）。`--no-energy`: ノイズ・外力・非等温で F 単調性が成り立たない場合。
- 既定列名は `templates/type/moose_*.i` の Postprocessor 名（`time,total_F,total_c`）。MICRESS は表形式出力の列名を `--energy-col/--mass-col/--time-col` で指定。
- `--code auto` は run/job に `*.dri` があれば MICRESS。ログ文言は `pf_patterns.py` の既定を `--patterns JSON` で上書き（`finished`, `step`（名前付きグループ t, dt）, `cutback`, `abort`, `rules` 等。`scripts/pf_patterns.py` の docstring）。**MICRESS の既定パターンは未検証（要確認）**: 終了マーカー・ステップ行が未設定の間、V0 は終了マーカーなしでは unknown（Exit_status=0 かつ `--t-end` 到達なら pass）、V1 は unknown。

## V0 正常終了
| 確認 | 根拠（MOOSE ログ） |
|---|---|
| 正常終了 | `Finished Executing`、`Exit_status = 0`（PBS） |
| 発散 | ログ中の `nan`/`inf`、`DIVERGED_*`（PETSc: `DIVERGED_FNORM_NAN`, `DIVERGED_LINE_SEARCH`, `DIVERGED_MAX_IT` など） |
| 打切り | `Aborting as solve did not converge`（dtmin までカットバックしても失敗） |
| 到達 | 最終 `Time Step N, time = T` の T ≥ end_time。walltime 切れは extend（restart）へ |
| 出力 | CSV の最終時刻とログの最終時刻が一致、exodus/checkpoint が破損していない |
- PRISMS-PF・自作コード: `--patterns` に終了マーカー等を指定（既定は MOOSE の文字列）。
- **MICRESS（文言はすべて要確認。下表の空欄を実ログで埋めて `--patterns` JSON にする）**:

| 確認 | ログの文言（要確認） | 失敗時の分類 |
|---|---|---|
| 正常終了マーカー | （空欄: 実ログから） | 無ければ V0 fail → PBS 層→ログ原因→unknown |
| 時刻・時間刻みのステップ行 | （空欄: 正規表現。グループ t, dt） | V1 の入力 |
| 時間刻みの縮小・やり直し | （空欄） | V1 |
| TQ/熱力学 DB の失敗 | （空欄） | input/parameter（DB 不整合・範囲外）、DB ファイル不在は input/missing_file、Thermo-Calc ライセンスは resource/license、TQ 内部クラッシュは software/crash |
| ライセンス取得失敗 | （空欄） | resource/license |
| .dri の構文・値エラー | （空欄） | input/syntax, input/parameter |
| restart ファイル不在 | （空欄） | input/missing_file |

## V1 反復収束
- 陰解法（MOOSE）: 各ステップの `k Nonlinear |R| = ...` が許容（`nl_rel_tol`, `nl_abs_tol`）まで下がる。反復数が `nl_max_its`（既定 50）に達していない。
- カットバック: `Solve Did NOT Converge` の回数/ステップ数 < 5%（`pf_check.py --max-cutback-frac`）。多発は dt 過大・初期界面が急峻・許容の過剰な厳しさ（`nl_abs_tol` が丸め誤差未満）を疑う。
- 適応 Δt: 最終 Δt が最大 Δt の 1e-3 未満に張り付かない（硬い挙動・不安定の兆候）。
- 反復数の推移: 界面形成・核成長・衝突（トポロジー変化）で一時的に増えるのは正常。単調増加は異常。
- 陽解法: Δt/Δt_crit を記録（`scripts/pf_params.py --dx ... --L/--M` の上限に対する余裕、下表）。

| スキーム | 安定上限（前進オイラー・中心差分、線形化） |
|---|---|
| Allen–Cahn | Δt ≤ 2 / (L(4dκ/Δx² + f''max)) |
| Cahn–Hilliard | Δt ≤ 2 / (M(κ(4d/Δx²)² + f''max·4d/Δx²)) ∝ Δx⁴ |
| 拡散 | Δt ≤ Δx²/(2dD) |
- f''max は平衡相での値（二重井戸 `m φ²(1−φ)²` で 2m）。上限は目安で、非線形項・異方性・異なる離散化では厳しくなりうる → 余裕 0.5 以下で運用し V2（Δt）で確認。

## V1（MICRESS 追加）時間刻みの自動制御と熱力学範囲
- 時間刻みの履歴（`pf_check.py` が step 行から取得）: 最終 dt/最大 dt ≥ `V1.dt_collapse_ratio`、縮小/やり直し回数/ステップ数 ≤ `V1.cutback_frac_max`。履歴は図にして job に残し、刻みが核生成・衝突・相変態で下がる箇所が物理的なイベントと一致するか確認。
- 線形化状態図: 温度・組成が線形化範囲内（範囲外の警告ログ、または入力と run の温度範囲の比較）。TQ 連携: 呼び出し失敗・収束失敗のログ件数 0。いずれも文言は要確認（`rules` に追加）。

## V2 離散化収束（Δx・Δt・界面幅）
- **界面の解像**:
  - 平衡界面の 1D 断面を tanh フィット（`pf_fit.py profile`）: 幅 W、位置 x0、最大偏差。**幅の定義（tanh の W / 10–90 / 最大勾配幅）を明記**し、`pf_params.py` の値と一致を確認。
  - 数値積分した σ_num = ∫[f + κ/2 φ′²]dx が設定 σ と一致（`pf_fit.py profile --kappa --m --sigma`。差は W/Δx の不足で増える）。
  - 目安: 10–90 幅内に 4–5 点以上（定義により必要点数が変わる → 採用値は V2 の収束で決める）。
- **格子ピン止め（lattice pinning）**: W/Δx が小さいと界面が格子点に留まり、駆動力が小さいとき界面速度が 0 になる/速度が界面位置の格子位相で振動する。界面の位置を Δx/2 ずらした初期条件で速度が変わらないことを確認。
- **格子収束（W 固定、Δx 減少）**: QoI の相対変化 < tolerance。`simwb.py conv --desc`、3 水準で `simwb.py gci`（h = Δx）。
- **界面幅収束（鋭い界面極限）**: W を減らし W/Δx 固定（Δx も同比で減少）。QoI が W→0 で一定値へ。W に線形依存 → 薄界面補正不足（反溶質トラッピング・カイネティック補正。Karma–Rappel 1998 の関係式、係数は補間関数に依存するので論文で確認）、W² 依存 → 補正済みモデルの期待挙動。観測次数は `simwb.py gci --h <W>` で出し、理論次数と比較。
- **時間刻み**: Δt 半減で QoI 差 < tolerance（BDF2/Euler の次数 2/1 を観測次数で確認）。陽解法は上記上限の余裕も。
- **Δx と Δt を同時に動かさない**（片方ずつ。Δx 収束は Δt を十分小さく固定）。
- **適応格子（AMR）**: 界面が常に最細レベルにあること（界面幅内の点数を最細レベル Δx で評価）。細分化・粗大化の閾値を変えて QoI 不変。AMR 直後の F の跳びは投影誤差 → 閾値/最細 Δx を変えて跳びが減るか確認。
- **MICRESS**: 数値界面幅（格子点数）`V2.interface_cells_min` 以上（`pf_params.py --dx` は MOOSE の W/Δx 換算用。MICRESS は .dri の格子点数をそのまま記録）。①格子間隔 Δx 収束（界面の格子点数固定、Δx を細かく）②界面幅（格子点数）収束（薄界面補正の有無を併記）③時間刻み制御の上限・係数の感度。**3 軸を同時に動かさない**。QoI は先端速度・先端半径・アーム間隔・固相率曲線。
- **格子異方性**: 等方条件で円/球が保たれる（x 軸方向と対角方向の半径比 ≈ 1）。異方性あり条件では格子を回転/異方性軸を変えて結果が変わらないこと。

- **MICRESS 追加**: 2D と 3D の差（アーム間隔・先端半径は次元依存。2D で見た結論を 3D に一般化しない）、デンドライト列の領域幅 ≥ 数アーム（`V4.domain_arm_spacing_ratio_min`）、拡散場の境界到達、外部温度場の切り出し領域・境界（`input.md`「熱履歴からの組織予測」）。

## V3 統計収束
- ノイズ・核生成・乱数初期条件: seed 違い n ≥ 5 で QoI の平均 ± t·SE（`simwb.py` の独立試行規約）。seed は job.yaml に記録。
- 粗大化: スケーリング域で粒子/結晶粒数が数百以上、n_seed 間で指数・速度定数のばらつきが tolerance 内。
- 時系列平均（定常成長速度等）は定常域のみ。`simwb.py blockavg <csv> --col N --skip n0` で平衡化除去と SE。
- **MICRESS 核生成**: 核密度・過冷度分布パラメータを振って組織指標の感度を取る（sensitivity exp）。seed n ≥ 5。結果が核生成パラメータに強く依存するなら、その不確かさを u_stat/感度として別記。
- 核生成: 核の数密度・誘導期間は seed 数が少ないと分散が大きい → 分布そのもの（核数のポアソン性など）を確認。

## V4 領域・境界
- 領域サイズ: 溶質/熱の拡散場が境界に到達していない（拡散長 D/V ≪ 領域）。組織サイズの数倍以上。
- スピノーダル・粗大化: 領域が最速波長 λ_max（`pf_params.py --c0`）に対し十分大きく（目安 ≥ 10 λ_max、経験則・要確認）、粗大化の終盤は粒径 ≪ 領域（有限サイズで指数が見かけ上低下）。
- 周期境界: 波長選択・組織が領域サイズに量子化されていないか、領域を 2 倍にして確認。
- 2D と 3D の差（デンドライト先端・粗大化の速度定数・粒成長の形状は次元依存）。2D で見た結論を 3D に一般化しない。
- 境界条件: ゼロフラックスと周期の差、移動フレーム（定常デンドライト）の境界距離。

## V5 物理整合（中心の一つ）
| 項目 | 手法 | 判定（`pf_check.py` 既定） |
|---|---|---|
| F の単調減少 | 勾配流（等温・外部仕事なし・ノイズなし）で全自由エネルギー F(t) が非増加 | 増加量 ≤ 1e-8·\|F0\|。増加 → Δt 過大・離散化・バグ |
| 質量（組成）保存 | CH・保存型拡散（ゼロフラックス/周期）で総組成の相対変化 | < 1e-6（非線形許容に依存） |
| エネルギー散逸率 | CH: dF/dt = −∫M\|∇w\|²dV、AC: dF/dt = −∫L(δF/δφ)²dV。F の時間差分とこの積分を比較（Postprocessor で出力） | 時間積分スキームの整合を確認（手動） |
| 平衡界面の等分配 | 1D 平衡界面で局所項と勾配項が各点で等しい: f(φ) = κ/2·φ′²（ビリアル）。∫f dx と ∫κ/2·φ′² dx の比 ≈ 1 | 比 1 ± 数 % ＋ W/Δx 依存 |
| 相分率 | 平衡到達後、てこの原理（状態図）と一致 | tolerance 内（手動） |
| 界面平衡 | 界面両側の組成が共通接線の平衡組成。球状粒子は Gibbs–Thomson で 1/R に比例してシフト | 手動 |
| φ の範囲 | 0 ≤ φ ≤ 1 からの逸脱。4 階の CH は最大値原理が成立せず微小オーバーシュートは数値誤りと限らない（Δx 細分化で減るか） | `--phi-min-col/--phi-max-col`, `--bounds-tol`（既定 1e-2） |
| 多相場 | Σφ_i = 1、非負 | 手動 |
| 弾性連成 | 力の釣合い（div σ ≈ 0）、固有ひずみの整合 | 手動 |
- F 単調性が成り立たない条件（判定対象外にして理由を記録）: 熱ノイズ・核生成、外部仕事（弾性境界の荷重・流れ連成）、温度が時間変化（等温でない）、非勾配流の定式化。
- AC は非保存型で φ 総量は保存しない（組成場 c を別に持つモデルでは c の総量を見る）。
- 保存則の確認は「何を保存するか」を system に書いてから: φ（CH）、溶質総量（KKS/WBM）、体積分率。

### MICRESS: 固相率と状態図（Scheil/てこ）— `pf_scheil.py`
- 線形化状態図で fs(T) を計算: Scheil `fs = 1 − ((Tm−T)/(Tm−TL))^(1/(k−1))`（TL = Tm + ml·c0）、てこ `fs = (TL−T)/((1−k)(Tm−T))`。同じ温度で fs_Scheil ≤ fs_sim ≤ fs_てこ（後方拡散・有限拡散は両者の間）。共晶（`--te`）以下は一次相の fs を打切り。
- 判定: 既定は帯判定（`V5.scheil_band_tol`）。固相拡散が無視できる条件（Scheil 的）は `--ref scheil` と `V5.scheil_rmse_max`。fail → physical/nonphysical（要確認: 線形化範囲・k・ml・c0・拡散係数・冷却速度）。
- 偏析・アーム間隔: 最終凝固部の組成を Scheil の Cl(fs) と比較（偏析比）。デンドライト一次/二次アーム間隔は冷却速度・温度勾配との関係式（Kurz–Fisher 型の指数則。係数は文献・合金で確認）と比較し、V2/V4 の収束後の値を使う。
- 表形式出力は `pf_scheil.py --export-csv` で CSV 化（列名・区切りは MICRESS の出力で要確認。`--T-col/--fs-col/--fl-col` は名前か 0 始まり番号）。

## V6 検証（validation）とコード検証
- **解析解**:
  - 1D 平衡界面の tanh プロファイルと界面エネルギー。二重井戸 `f = mφ²(1−φ)²`: φ=½(1+tanh(x/W))、W = 2/a、a = √(2m/κ)、σ = √(2κm)/6 = κa/6。
  - 円/球の収縮（曲率駆動 AC）: 界面速度 V = −Lκ·(d−1)/R より `R² = R0² − 2(d−1)·Lκ·t`（2D: 2Lκ、3D: 4Lκ。L は AC の緩和係数、κ は勾配係数。R ≫ W、初期過渡を除く）。`pf_fit.py coarsen --n 2 --area-col area_eta` の K が −2(d−1)Lκ。
  - 一様駆動力下の平面界面速度: 界面モビリティ μ = Lκ/σ、V = μ·ΔG（ΔG: 相間のエネルギー密度差、ΔG·W/σ ≪ 1）。
  - スピノーダル分解の初期段階の線形理論: ω(k) = −Mk²(f″(c0) + κk²)。f″(c0)<0 で k_c² = |f″|/κ、最速 k_max² = |f″|/(2κ)、ω_max = M f″²/(4κ)（`pf_params.py --c0`）。位相構造因子 S(k,t) の成長率と比較。
  - Gibbs–Thomson（曲率と界面温度/組成の関係）。平面界面の拡散律速成長（Stefan 問題の相似解、x ∝ √t）。
- **ベンチマーク**: PFHub（NIST）。手順雛形は `templates/type/pfhub_benchmark.md`。番号と内容（1: スピノーダル分解、2: Ostwald 熟成、3: デンドライト凝固、4: 弾性連成析出、7: MMS、8: 核生成）は PFHub 公式ページで要確認。仕様（式・パラメータ・初期条件・提出 metric）を一字一句そのまま使う。
- **理論・実験**: デンドライト先端選択（microsolvability: σ* = 2d0·D/(R²V)）、LSW 粗大化則（⟨R⟩³ ∝ t, α=1/3）、粒成長則（⟨R⟩² ∝ t, α=1/2）、SDAS・λ の実験値。キャリブレーションに使ったデータと検証データを分ける。
- **MMS**: 解析的な φ(x,t) からソース項を作り（MOOSE は `BodyForce`/`ADMatReaction` 等の Kernel、自作は項を追加）、Δx・Δt を細分化して理論次数（空間 2 次、BDF2 時間 2 次など）で収束を確認。Dirichlet/周期など MMS 解に整合する境界を使う。
- **実験・他コード比較**: 同じ物性・同じ量・同じ位置で比較。モデルの人工パラメータ（W, L）を物性ではなく結果の感度として扱う。

## V7 再現性
- 決定論的部分は再実行で一致（並列直接法は丸め差のみ）。反復法・並列数・コンパイラで丸め差が出る → 差が V3 の SE 内か確認。
- ノイズ・ランダム IC は seed を job.yaml に記録し、並列数を変えて同一結果になるか確認（MOOSE の `RandomIC` の並列依存性は要確認）。
- コードの version（`system.code.version`、git hash / MOOSE のコミット）・バックエンド・入力ファイル・TDB の hash を記録。

## 失敗パターン
failure は `failures.md` の category/subcategory/action（`pf_check.py` が出す既定。人が確認して確定）。

| 症状 | 原因 | 対処 | category/subcategory | action |
|---|---|---|---|---|
| 界面が格子に沿って角張る/止まる | W/Δx 不足（格子ピン止め） | Δx↓ または W↑、界面位置のずらしで確認 | numerical/instability（手動判定） | fix-input |
| 自由エネルギーが増加（`V5.energy_increase_rel`） | Δt 過大・不安定スキーム・AMR 投影・ノイズ | Δt↓、安定化スキーム、ノイズ有無の確認 | numerical/instability（要確認） | fix-input |
| 核が消える | 初期半径 < 臨界半径 R* | 初期半径↑、過冷度/過飽和度確認 | physical/nonphysical | redesign |
| 組成が保存しない（`V5.mass_rel`） | 境界条件・非保存形・非線形許容 | 保存形、境界フラックス、`nl_rel_tol` を絞る | physical/conservation | redesign |
| 成長速度が W に依存 | 薄界面補正の欠如 | 補正、W を小さく | physical/nonphysical（V2） | redesign |
| カットバック連発・dt 張り付き（`V1.cutback_frac_max`, `V1.dt_collapse_ratio`） | Δt 過大、初期界面が鋭い、トポロジー変化 | Δt↓、初期プロファイルを tanh、最大伸長率↓。MICRESS: 自動制御の上下限・係数 | numerical/instability | fix-input |
| Newton が上限到達・`DIVERGED_MAX_IT` | 許容・初期値・Δt | 許容・解法・Δt | numerical/nonconvergence | fix-input |
| nan/inf、`DIVERGED_FNORM_NAN` | 発散 | Δt↓、初期条件・入力の単位 | numerical/nan または divergence | fix-input（繰り返すなら redesign） |
| φ が [0,1] を超える（`V5.phi_bounds_tol`） | 勾配項と障壁のバランス、Δt、CH の最大値原理の欠如 | Δx・Δt 細分化で減るか | physical/nonphysical | redesign |
| 粗大化指数が理論と違う | 過渡域、領域有限、W/R 大、体積分率大 | `pf_fit.py coarsen` の窓ごとの局所指数、領域・W を変える | physical/nonphysical（V6） | redesign |
| 粒子が消えない/溶ける（Ostwald） | 臨界半径以下 | 正常（物理）。粒子数の時系列で扱いを決める | — | — |
| 単位・換算の誤り | κ, m, L, M の無次元化漏れ | `pf_params.py` で再計算し input と照合 | input/parameter | fix-input |
| 熱力学 DB/TQ 呼び出し失敗（MICRESS） | DB・元素・相名・温度範囲の不整合 | DB・.dri の成分/相の対応、範囲を確認 | input/parameter（DB 不在は input/missing_file、TQ 内部クラッシュは software/crash） | fix-input |
| 線形化範囲外（MICRESS） | 温度・組成が線形化範囲外 | 範囲を広げて再線形化か exp 条件を変更 | input/parameter | fix-input |
| ライセンス取得失敗（MICRESS・Thermo-Calc） | ライセンスサーバ・同時実行数 | 空きを待って再投入 | resource/license | rerun |
| fs が Scheil/てこの帯外（MICRESS） | k・ml・c0・拡散係数・冷却速度の不整合 | `pf_scheil.py` の入力と .dri の対応を確認 | physical/nonphysical | redesign |
| 外部温度場と熱力学データの不整合（液相線・固相線・潜熱） | 熱解析と線形化/TQ の物性差 | 物性を揃える（`input.md` 熱履歴節） | physical/nonphysical（要確認） | redesign |
| walltime 超過・OOM・ディスク満杯 | 計算量・メモリ・出力量 | `classify_pbs`（resource/*）。extend は restart | resource/timeout 等 | extend / fix-resources |

## 参考
- PFHub: https://pages.nist.gov/pfhub/
- MICRESS: ACCESS e.V. 提供のマニュアル・サポート資料（version ごとの .dri キーワード・出力・推奨界面幅は要確認）、Steinbach et al., Physica D 94, 135 (1996)（多相場）
- Karma & Rappel, PRE 57, 4323 (1998); Karma, PRL 87, 115701 (2001)
- Provatas & Elder, *Phase-Field Methods in Materials Science and Engineering* (2010)
- Jokisaari et al., Comput. Mater. Sci. 126, 139 (2017)（PFHub ベンチマーク）
- Cahn & Hilliard, J. Chem. Phys. 28, 258 (1958)（線形理論）、Lifshitz–Slyozov / Wagner (1961)（LSW）
