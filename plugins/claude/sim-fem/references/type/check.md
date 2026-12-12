# FEM: check— 検証手法

## 自動化スクリプト（プラグインルート基準）
| 目的 | コマンド | レベル |
|---|---|---|
| V0/V1 判定 → job.yaml 用 YAML（fail 時は `failure:` 付き） | `uv run python scripts/fem_check.py jobs/<job>/runs/<n> [--exit-status N] [--inc-csv inc.csv]` | V0, V1 |
| エネルギー収支（CSV） | `uv run python scripts/fem_balance.py energy energy.csv [--quasi-static] [--run-dir <run>]` | V5 |
| 反力釣合い | `uv run python scripts/fem_balance.py reaction --reactions R1 R2 --applied F [--run-dir <run>]` | V5 |
| h=(V/N)^(1/d) と gci コマンド生成 | `uv run python scripts/fem_mesh_h.py --vol V --dim d --n N1 N2 N3 --phi f1 f2 f3 --order p --qoi disp\|stress` | V2 |
| QoI 抽出・収束表への追記 | `uv run python scripts/fem_extract.py out.csv --col <列> --stat last --append-csv analysis/verification/mesh_conv.csv --label-col h --label <h>` | V2, analyze |
| 収束表 | `uv run python scripts/simwb.py conv ...` / `gci ...` | V2 |
| MMS 次数・パッチテスト判定 | `uv run python scripts/fem_order.py order --h ... --err ... --expect p` / `patch --err ...` | V6 |

- 終了コード（全スクリプト共通）: 0 fail なし（`unknown` を含む。CalculiX の V1 など）/ 1 fail あり / 2 入力不正（run_dir・対応ログ・必須列なし）。出力は job.yaml `verification` に貼り、`failure:` ブロックは `runs[-1].failure` に貼る。`diagnosis` は人が書く。
- 閾値は `thresholds.json`（キー `<level>.<metric>`）。上書きは `--threshold KEY=VALUE`（繰り返し可）または metadata.yaml `verification.thresholds`。`--run-dir` は metadata.yaml を探すためだけに使う（`fem_check.py` は run_dir から自動）。evidence に `キー=値[default|metadata|cli]` が入る。
- **FEM の規約**（スクリプト・ガードが前提とする記録）: ①収束試験で採用した h を `metadata.yaml: design.fixed.h_converged` に記録（`fem.convergence.depends_on_h` が job `params.h` と比較）。②run ディレクトリに `energy.csv`（列 ALLIE, ALLKE, ALLWK 必須、ALLAE, ALLVD, ALLFD, ETOTAL 任意）と `reaction.csv`（列 `RF`=反力、`APPLIED`=外力。最終行を使う。列名は大文字化して照合）。③履歴 `history.csv`（列 `U_MAX`, `S_MISES_MAX`, 任意で `J_MIN`=体積比 J の最小値）、パッチテスト `patch.csv`（列 `ERR`）、QoI 表 `analysis/qoi.csv`（列 `VALUE`）。④`system.geometry.units`（例 mm-N-s-MPa）と `system.materials[].params.density`・`source`。
- ガードレール: `guardrails.json`（ゲートで止める/警告するルール）。script ルールは `fem_guard.py`（`depends-h`/`units`/`locking`/`sources`）と `fem_balance.py` を呼ぶ。run ディレクトリに `energy.csv`（ALLIE/ALLKE/ALLWK/ALLAE/ETOTAL）と `reaction.csv`（列 `RF`=反力、`APPLIED`=外力。最終行を使う）を置く規約。`fem_guard.py` の `depends-h`/`units`/`sources` は metadata.yaml の読み込みに PyYAML が必要（無ければ exit 2）。`depends-h` は `design.fixed.h_converged` に収束試験で採用した h を記録する前提。
- 判定はジョブ（`submit.sh`）に入れない。結果確認時（`verify-results`）に実行する。
- 層の分類順: `classify_pbs`（scheduler/resource: Exit_status と `pbs.log`。Abaqus ライセンス失敗は resource/license、メモリ超過は resource/memory）→ アプリのログ（software/input/numerical）。PBS 層の fail では V1 は `unknown`（ログが途中で切れるため）。
- Abaqus `.sta` の列配置は Abaqus の version で異なり得る。パーサは「小数表記の連続 3 値 = 総時間・ステップ時間・増分時間」とみなす（要確認: 使用 version で 1 度目視照合）。陽解法の `.sta` は増分行を解析できない場合がある。
- CalculiX の V1、FEniCS の V0/V1 は自動判定未対応（`--marker` で V0 のみ）。

## V0 正常終了
- Abaqus: `.sta` 末尾 `THE ANALYSIS HAS COMPLETED SUCCESSFULLY`、`.msg/.dat` の `***ERROR`、`***WARNING` の件数と種類（`negative eigenvalues`, `excessive distortion`, `zero pivot`, `numerical singularity`）。
- MOOSE/FEniCS: 終了ステータス、`Solve Did NOT Converge`、`DIVERGED_*`（PETSc）。
- CalculiX: stdout に `Job finished`、` *ERROR` の有無。
- Abaqus 未完了の `.sta` 末尾は `THE ANALYSIS HAS NOT BEEN COMPLETED`。`.msg` の `TOO MANY ATTEMPTS MADE FOR THIS INCREMENT`、`TIME INCREMENT REQUIRED IS LESS THAN THE MINIMUM SPECIFIED` は V1 fail の直接証拠。
- 予定の全ステップ・全時間に到達（`.sta` 最終行の総時間 = ステップ時間の合計）。
- 出力の完全性: `.odb`/`.e`/`.frd` が生成され、QoI 抽出に必要な出力要求（場・履歴）が実在する。
- PBS: Exit_status = 0。ただし Abaqus は解析失敗でも 0 を返すことがあり、**ログのマーカーを正とする**（要確認: 使用ラッパ）。

## V1 反復収束
- **非線形（Newton）**: 各増分で残差（力・モーメント・熱流）が許容値（Abaqus 既定 R_n^α=0.005 × 平均力）以下、変位補正が許容以下。二次収束しているか（残差が 1 反復ごとに 2 桁近く減る）→ 接線剛性の整合性。
- **MOOSE**: `Nonlinear |R|` の履歴を time step ごとに確認（`fem_check.py`）。`Solve Did NOT Converge!` は dt 自動縮小（`IterationAdaptiveDT`）を使っても発生し得るので、最終的に全 step が `Solve Converged!` かを見る。`nl_rel_tol`/`nl_abs_tol` が QoI に対して十分小さいか（既定値のままにしない）。
- **許容値の妥当性**: Abaqus 既定の力残差許容（時間平均力の 0.5%）は QoI（応力・反力）の許容差より緩い場合がある。V2 の水準比較より小さな変化を見たいときは許容値を厳しくして再実行し QoI 不変を確認。
- **線形ソルバ**: 反復法の相対残差（例 1e-8）、前処理の効果、`DIVERGED_ITS` なし。
- **増分制御**: カットバックの回数、増分が最小値に達していない、荷重比が 1.0 に到達。
- **陰解法の負の固有値**: 座屈・材料不安定・接触チャタリングのサイン（物理か数値かを判別）。
- **失敗パターン**（`fem_check.py` が自動分類するものは「自動」列に ○。分類は `failures.md` の層・action に従う）
  | 症状 | 原因 | 対処 | category / subcategory | action | 自動 |
  |---|---|---|---|---|---|
  | `TOO MANY ATTEMPTS` / `TIME INCREMENT REQUIRED IS LESS THAN THE MINIMUM` | 接触の不連続・材料軟化・座屈 | 増分↓、接触安定化、粘性正則化、弧長法（Riks） | numerical / nonconvergence | fix-input | ○ |
  | excessive distortion | 大変形・メッシュ粗・要素タイプ | リメッシュ/ALE、要素変更、メッシュ細分化 | numerical / instability | fix-input（離散化起因なら redesign） | ○ |
  | zero pivot / numerical singularity | 拘束不足・未接続部品・材料 0 剛性（座屈・材料不安定なら numerical。要確認） | 剛体モード拘束、接続確認 | input / parameter | fix-input | ○ |
  | MOOSE `DIVERGED_LINE_SEARCH` / `DIVERGED_MAX_IT` / `Solve Did NOT Converge` | 初期値・接線不整合・材料の非凸 | 初期値/dt 見直し、`-snes_test_jacobian` 等でヤコビアン検証（要確認: オプション名は version 依存） | numerical / nonconvergence | fix-input | ○ |
  | MOOSE `DIVERGED_DTOL` | 残差の発散 | dt・初期値・材料の見直し | numerical / divergence | fix-input（繰り返すなら redesign） | ○ |
  | MOOSE `DIVERGED_FNORM_NAN` / `DIVERGED_NANORINF` | NaN/Inf の発生 | 最初に出た time step・変数を特定 | numerical / nan | fix-input | ○ |
  | MOOSE `*** ERROR ***`（ファイル不在以外） | 入力の誤り（実行時エラーの可能性もあり要確認） | メッセージのオブジェクト・パラメータを修正 | input / parameter（ファイル不在は missing_file） | fix-input | ○ |
  | CalculiX `*ERROR reading ...` / その他 `*ERROR` | 入力の構文エラー / 値の誤り（後者は要確認） | 該当カードを修正 | input / syntax・parameter | fix-input | ○ |
  | segfault / `MPI_ABORT` | ソフトウェア異常。最初に落ちた rank のログを確認 | version・並列数・入力の切り分けを報告 | software / crash・mpi_abort | report | ○ |
  | walltime 超過 / メモリ超過 / ライセンス取得失敗（Abaqus ライセンス待ち・不足を含む） | 資源・ライセンス不足（`pbs.log` と stdout の文字列。書式は要確認） | walltime・mem を調整 / ライセンス空きを確認して再投入 | resource / timeout・memory・license | extend・fix-resources・rerun | ○ |
  | 応力がチェッカーボード | 体積ロッキング・アワーグラス | ハイブリッド/2 次要素、アワーグラス制御 | numerical / instability（目視で判断） | redesign | |
  | `negative eigenvalues`（.msg） | 座屈・材料不安定・接触の開閉 | 物理なら Riks/安定化、数値なら接触定義・増分を見直し | physical / nonphysical か numerical（目視） | redesign / fix-input | |
  | 荷重–変位が途中で不連続に落ちる | 座屈・スナップ | 弧長法、初期不整、荷重制御→変位制御 | physical / nonphysical（目視） | redesign | |
  | 陽解法で Δt が極小・ALLKE 急増 | 要素歪み・接触衝撃・荷重速度過大 | 荷重を滑らか化（smooth step）、質量スケーリング見直し | numerical / instability | fix-input | |
- **カットバック率**: `V1.cutback_ratio_warn`（既定 0.1）を超えると notes に警告（verdict は変えない）。

## V2 離散化収束（中心）
- **h 細分化 3 水準以上**（細分化比 r ≥ 1.3、一様に細分化するか、局所細分化なら全体の代表格子幅 h = (V/N)^{1/d} を使用）→ `simwb.py gci --phi f1 f2 f3 --h h1 h2 h3 --p-theory p`。
  - 理論次数: 変位は h^{p+1}、応力/ひずみは h^{p}（p = 要素次数）。観測次数が大きく外れる → 漸近域外・特異点・ロッキング。
- **手順**: ①最粗でも主要な変形・応力分布を表現できる水準から開始 → ②全水準でメッシュ以外を同一（要素タイプ・積分・ソルバ許容・ステップ）→ ③QoI は全水準で同じ定義・同じ位置から抽出 → ④`fem_mesh_h.py` で h と gci コマンドを得る → ⑤水準ごとに `fem_extract.py --append-csv` で収束表を作り `simwb.py conv`。
- **h の定義**: 要素数 N を使った h=(V/N)^{1/d}（2D は V=面積）。高次要素・局所細分化では N の数え方（要素数/節点数/自由度）を固定して記録。
- **局所量**（最大応力・SIF）は積分量（反力・ひずみエネルギー）より収束が遅い。QoI ごとに GCI。
- **p 細分化**: 要素次数を上げて QoI の変化。
- **要素タイプの感度**: 完全積分/低減積分/非適合モード/ハイブリッドで QoI を比較（ロッキング・アワーグラスの検出）。
- **エネルギーノルム**: ひずみエネルギーの収束（h^{2p}）は全体指標として有効。
- **誤差推定**: ZZ（応力回復）誤差推定、Abaqus の誤差指標出力変数（名称・利用可否は version で要確認）、適応メッシュの指標。
- **時間刻み**: 動的・過渡解析で Δt 半減の感度。陽解法は安定限界 Δt_crit ≈ L_min/c_d（質量スケーリングの影響を確認）。
- 応力特異点で応力が細分化とともに増え続ける → QoI の定義を見直す（特異点は収束しない）。

## V3 統計収束
- 決定論的 FEM では通常対象外（job の `required` に入れない）。対象になるのは: 確率的材料場・ランダム初期不整・モンテカルロ入力不確かさ、定常振動の時間平均など。
- 確率的入力: seed を job.yaml に記録、n ≥ 3（推奨 5 以上）の独立試行で平均 ± `t s/√n`、試行数を増やして平均・分散が安定すること。
- 動的応答の時間平均: 過渡を除き整数周期で平均（`simwb.py blockavg`）。

## V4 領域・境界
- 無限領域の切断（地盤・周囲材）: 領域サイズ掃引、無限要素。
- サブモデル: 境界の位置を変えて QoI 不変。
- 対称境界の妥当性（非対称モードの有無）。座屈・振動・分岐問題は全体モデルで固有値を確認。
- 境界条件の理想化: 拘束位置・剛性（弾性支持 vs 剛固定）の感度。荷重の与え方（分布荷重 vs 変位制御 vs 集中荷重）の差。集中荷重・点拘束近傍はサンプリング位置を離す（サンブナンの原理）。
- 周期境界・代表体積要素（RVE）: RVE サイズ掃引で有効特性が一定。

## V5 物理整合
- **反力釣合い**: 反力の総和 = 外力（`V5.reaction_balance_rel`）。
- **エネルギー収支（陽解法・動的）**: ALLWK ≈ ALLIE + ALLKE + ALLVD + ALLFD …（全エネルギー ETOTAL ≈ 一定: `V5.etotal_drift_rel`）。アワーグラスエネルギー ALLAE / 内部エネルギー ALLIE（`V5.allae_allie_max`）。準静的なら ALLKE/ALLIE（`V5.allke_allie_max`）。
- **ひずみエネルギーと仕事**（静的線形）: 外力仕事 = 2 × ひずみエネルギー（Clapeyron）。静的で ALLWK ≈ ALLIE（散逸なし）。
- **対称性**: 対称問題で解が対称。
- **熱**: 熱流の収支（流入 = 流出 + 蓄熱）。
- **非圧縮性・体積保存**（超弾性・塑性）: J ≈ 1。
- **陽解法の判定閾値**（`fem_balance.py energy`、値は `thresholds.json`）: `V5.etotal_drift_rel`, `V5.allae_allie_max`（文献・社内基準で 1–10% と幅がある → 要確認）, `V5.allke_allie_max`（`--quasi-static` 時のみ）。`V5.allie_min_frac` 未満の序盤（ALLIE ≈ 0）は比を評価しない。ALLAE 列が無いと V5 は `unknown`（YAML は出力、exit 2）。fail は physical / conservation（redesign）。
- **剛体モード・固有値**: 無拘束モデルの固有値解析で剛体モード数 = 6（3D）/ 3（2D）、残りが正。
- **接触**: 貫入量、接触力の総和 = 外力、摩擦散逸（ALLFD）が正。
- 応力・ひずみの物理的範囲（降伏面上・負の体積なし）。

## V6 検証（validation）とコード検証
- **パッチテスト**: 一定応力状態を厳密に再現（新要素・UMAT 必須）。不規則に歪ませた要素群に線形変位場を課し、応力が機械精度で一定（`fem_order.py patch --err ...`、閾値 `V6.patch_test_tol`）。反復法ソルバでは `--threshold V6.patch_test_tol=...` で緩める。
- **UMAT/ユーザー材料**: 単一要素で単軸引張・純せん断・体積変化を行い解析解・弾性接線の数値微分と比較（接線不整合は二次収束の喪失として V1 に現れる）。
- **MMS（Method of Manufactured Solutions）**: 解析解を仮定してソース項（体積力）を作り、メッシュ水準ごとに L2/H1 誤差ノルムを求め理論次数（L2: p+1、H1: p）で収束することを確認（コード検証。許容は `V6.mms_order_tol`）。`fem_order.py order --h ... --err ... --expect p`。V6 fail は physical / nonphysical（redesign）。FEniCS/MOOSE/deal.II は MMS 用の体積力・境界値を入力で与えやすい。商用コードは解析解が使える問題（下記ベンチマーク）で代用。
- **ベンチマーク**: 解析解（厚肉円筒・平板の穴の応力集中 Kt=3・片持ち梁・Hertz 接触・Euler 座屈）、NAFEMS ベンチマーク。
- **実験比較**: 荷重–変位曲線、ひずみゲージ、DIC 場（同じ位置・同じ量で比較）。キャリブレーションに使ったデータとは別のデータで検証。

## V7 再現性
- 同 input で結果一致（並列の直接法は丸め差のみ）。ソフトの version・ソルバ設定を記録。
- 並列数（MPI ランク/スレッド）を変えた QoI 差が反復法許容差内。
- 記録: コード・version・ユーザーサブルーチンのハッシュ、メッシュファイル（または生成スクリプト + gmsh version）、材料パラメータ出典。

## 参考
- ASME V&V 10-2019（固体力学の V&V）
- Roache (1998); Oberkampf & Roy, *Verification and Validation in Scientific Computing* (2010)
- NAFEMS benchmark publications
