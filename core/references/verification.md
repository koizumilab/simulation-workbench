# 検証フレームワーク（全種別共通）

全種別に共通する問い: **QoI（目的量）が、数値パラメータに対して許容差 `aim.qoi[].tolerance` 以内で収束しているか**。収束の対象を V0–V7 に分け、種別ごとの具体的手法は `references/type/check.md` に書く。

## 検証レベル

| Lv | 名称 | 問い | 主な手法 |
|---|---|---|---|
| V0 | 正常終了 | ジョブは最後まで走ったか | Exit_status、終了マーカー、エラー/警告 grep、出力ファイル完全性 |
| V1 | 反復収束 | 1 ステップ内の非線形/線形反復は収束したか | 残差履歴、反復回数上限到達の有無、許容値設定の妥当性 |
| V2 | 離散化収束 | 解像度（基底・メッシュ・時間刻み・粒子数）を上げても QoI は変わらないか | 逐次細分化、相対変化、Richardson 外挿、観測次数、GCI |
| V3 | 統計収束 | 確率的/時間平均量の標本は十分か | 平衡化区間の除去、ブロック平均、自己相関時間、独立試行（seed）間の分散 |
| V4 | 系サイズ・領域 | 系サイズ・領域・境界位置の影響は許容内か | サイズ掃引、1/N・1/L 外挿、境界距離の感度 |
| V5 | 保存則・物理整合 | 保存則・対称性・物理的制約を満たすか | エネルギー/質量/運動量収支、ドリフト、対称性、正値性、熱力学的一貫性 |
| V6 | 検証（validation） | モデルは現実/参照解を再現するか | 解析解、ベンチマーク、実験値、上位理論との比較 |
| V7 | 再現性 | 同じ入力で同じ結果が出るか | 再実行、並列数・コンパイラ依存の差、乱数 seed 記録 |

- **V0 が `fail` の run は必ず `failure.category` を持つ**（層と category は `failures.md`）。V0 の判定は「Exit_status → pbs.log（scheduler/resource）→ アプリのログ（software/input）」の順に原因を分けることと一体。
- V0–V1 は全 job 必須。V2–V4 は `kind: convergence` exp で保証し本番 exp では `depends_on` で参照するのが基本。
- **合格の定義**: 各レベルの指標が許容値以内、かつ根拠（数値・図のパス）が job.yaml `verification` または metadata.yaml `verification.exp_level` にある。
- V6 は「正しい方程式を解いているか」、V1–V4 は「方程式を正しく解いているか」。混同しない。

物理的妥当性の共通観点（定義域・和・収支・単調性・領域・桁・参照比較）は `physical-validity.md`、ゲートで機械的に検査するルールは `guardrails.md`。

## 判定値（verdict）

全レベル・全記録（job.yaml `verification.<Lv>` と `runs[].verdict`、metadata.yaml `verification.exp_level`、スクリプト出力、checker 出力）で次の 4 値のみを使う。

| verdict | 意味 | 必須の付随情報 |
|---|---|---|
| `pass` | 基準を満たす | evidence（数値・ファイル・該当行） |
| `fail` | 基準を満たさない | evidence。run には diagnosis |
| `n/a` | その job / exp に該当しない | 理由を evidence に |
| `unknown` | 自動判定できない。人の確認が必要（ログ形式が未対応、判定対象の記録なし、目視項目） | 何が足りないかを evidence に |

- **ゲート（check→analyze）を通るのは `pass` と `n/a` のみ**（`verification.required` のレベル、`status: excluded` の job を除く）。`fail` は diagnosis → fix/extend/redesign。`unknown` は人が確認して `pass` / `fail` に書き換える（根拠を evidence に）。
- 判定不能を `fail` に倒さない（原因の誤診につながる）。`pass` にも倒さない。
- `simwb.py validate`: 集合外の値は ERROR、`pass`/`fail` で evidence が空なら WARN、phase が `analyze` 以降で required レベルに `fail`/`unknown`/空が残れば ERROR。

## 判定の実行タイミング
判定は結果確認時（`verify-results`）に逐次実行し、ジョブ（`submit.sh`）に入れない（計算ノードにプラグインが無い場合があり、閾値を変えて再判定できるため）。例外として `submit.sh` 末尾の任意・既定無効の簡易検証ブロック（終了マーカー grep と出力ファイルの存在確認 → `runs/<n>/quick_check.txt`、ジョブの終了コードは変えない）。`quick_check.txt` は V0 の evidence の補助であり判定ではない。

## 種別チェックスクリプトの呼び出し規約

`uv run python scripts/<prefix>_check.py jobs/<job>/runs/<n> [options]`（prefix は `type.json`）。

- stdout: `verification:` で始まる YAML（job.yaml に貼れる）。補足は `#` コメント。自動判定できないレベルは `unknown`。fail があれば末尾に `failure:` ブロック（`failures.md`、`runs[-1].failure` に貼る）。
- exit code: `0` = fail なし（unknown 含む）、`1` = fail あり、`2` = 入力不正。
- 共通モジュール `simcheck.py`（`Verdict`/`Failure`、`emit`、`classify_pbs`、`load_thresholds`、`validate_schema`）を使う。対象は V0/V1 が基本。V2 以降の水準比較は `simwb.py conv|gci|blockavg|concat`。
- 出力は出発点。`unknown`・対象外項目・ログに出ない異常は人が確認して確定する。

## 閾値

判定の数値閾値は種別の `thresholds.json`（プラグインでは `references/type/thresholds.json`）に置き、コードに埋め込まない。

- キー: `<level>.<metric>`（level は `V0`–`V7`、metric は英小文字+`_`）。種別内で一意。`_` 始まりはコメント。
- 値: 数値・文字列・真偽値。`unit` は単位、`source` は出典（根拠が弱ければ「経験則・要調整」）。
- 優先順位: CLI `--threshold KEY=VALUE` > metadata.yaml `verification.thresholds`（値のみ。理由は判断ログ） > 種別の既定。既定に無いキーは WARN。
- QoI の許容差は閾値ではなく `aim.qoi[].tolerance`。

## 共通手法

### 逐次細分化と相対変化（V2, V4）
水準を細かくしながら QoI を計算し、`|Q_i − Q_{i-1}|` が tolerance 未満となった最初の水準を採用（安全側に 1 段上を推奨）。振動する収束は外挿せず、最後の数水準の振れ幅を不確かさとする。`simwb.py conv`。

### Richardson 外挿・観測次数・GCI（V2）
3 水準 h1<h2<h3（細→粗）、比 r = h2/h1 = h3/h2 一定、QoI φ1, φ2, φ3:
- 観測次数 `p = ln|(φ3−φ2)/(φ2−φ1)| / ln r`（r 非一定時は Celik et al. 2008 の反復式）
- 外挿値 `φ_ext = φ1 + (φ1−φ2)/(r^p − 1)`
- `GCI_fine = 1.25 |(φ1−φ2)/φ1| / (r^p − 1)`（3 水準以上の安全係数 1.25）
- 漸近域の確認: `GCI_23 / (r^p GCI_12) ≈ 1`
- p が理論次数から大きく外れる → 漸近域外。水準を追加。
- 収束比 `R = (φ1−φ2)/(φ2−φ3)`: 0<R<1 単調収束 / −1<R<0 振動収束 / |R|>1 発散
- `scripts/simwb.py gci`

### 人工パラメータを収束軸にする場合（V2）
- 極限で QoI が一定になることを示す（「小さくした」だけでは収束としない）。有限値で止めるなら QoI の感度と許容差から根拠を書く。
- 他の離散化パラメータと同時に動かさない（比を固定した系列と、一方を固定した系列を別に取る）。
- 物理が変わる量をスケーリングする場合は、無次元数が保たれるかを併記。

### 平衡化区間の検出（V3）
有効標本数 `N_eff = (N−t0)/g` を最大化する t0 を選ぶ（Chodera 2016）か MSER。前半/後半の平均差が標準誤差の 2 倍以内。

### ブロック平均・自己相関（V3）
標準誤差を `σ/√N` で出さない。ブロック長を増やして標準誤差がプラトーになる値を採用（Flyvbjerg–Petersen）。`g = 1 + 2 Σ ρ(k)`、`SE = σ √(g/N)`。`simwb.py blockavg`（`--col` は 0 始まりの番号または列名）。extend した複数 run は `simwb.py concat` で時刻連結してから渡す。

### 独立試行（V3, V7）
seed・初期配置を変えた n ≥ 3（推奨 5）試行。平均 ± `t_{n−1} s/√n`。seed は job.yaml に記録。

### 収支検査（V5）
`R = Σ流入 − Σ流出 − ΔΣ蓄積（+ 生成源）`、`ε = |R| / max(|流入|, |流出|, |ΔΣ蓄積|)` が許容未満で pass。符号規約を evidence に書く。分母が 0 に近い場合は基準量を明示。差が出たら離散化（V2）・反復打切り（V1）・境界条件を切り分ける。種別例は `references/type/check.md`。

### 数値不確かさの合成（analyze で使用）
`u_num = sqrt(u_disc² + u_stat² + u_size² + u_iter²)`。比較の差 Δ が `2 u_num`（2 つの job の不確かさは `sqrt(u_a² + u_b²)` で合成）を超えて初めて有意。

## 判定の記録
job 単位（V0, V1, V5 など）は `job.yaml: verification.<Lv>: {verdict, evidence}`、job をまたぐ判定（V2 水準比較・V3 seed 間・V4 サイズ掃引）は `metadata.yaml: verification.exp_level.<Lv>: {verdict, evidence}`。evidence は数値・ファイルパス・該当行。fail の run は `runs[-1].failure`（`failures.md`）も記録する。

## 文献
Roache (1998)、Celik et al., J. Fluids Eng. 130, 078001 (2008)（GCI）、ASME V&V 20-2009、Flyvbjerg & Petersen (1989)（ブロック平均）、Chodera, JCTC 12, 1799 (2016)（平衡化検出）。
