# ガードレール（ゲートで機械的に止める/警告するルール）

注意事項は文書だけでなくゲートで実行されるルールとして持つ。`simwb.py guard` が評価し、結果を exp に残す。

## ゲート

| gate | 評価する時点 | 越える遷移 | スキル |
|---|---|---|---|
| `design` | design の終わり | design → input | design-conditions |
| `input` | input の終わり | input → run（qsub の前提） | verify-inputs |
| `check` | check の終わり | check → analyze | verify-results |
| `analyze` | analyze の終わり | analyze → done | discuss-results |

`uv run python scripts/simwb.py guard <exp_dir> --gate <gate> [--job J] [--json]`。exit 0 = 合格、1 = 不合格、2 = ルール定義・入力の不正。`--job` は部分評価（`.guard/<gate>.partial.json`、ゲート判定には使わない）。

## ルール形式

`core/guardrails.json`（id は `core.`）と `types/<type>/guardrails.json`（id は種別 prefix）。プラグインでは `references/{core,type}/guardrails.json`。

| キー | 内容 |
|---|---|
| `id` | `<prefix>.<領域>.<名前>`（小文字・数字・`_`）。一意 |
| `gate` | `design \| input \| check \| analyze` |
| `severity` | `error`: fail/unknown でゲート不合格（解除は修正か waiver）。`warn`: 表示と記録のみ |
| `summary` | 何を守るか |
| `scope` | `exp`（exp に 1 回）/ `job`（各 job、excluded 除く。既定）/ `run`（各 job の最新 run） |
| `check` | `script` / `manual` / `builtin` のいずれか 1 つ |
| `ref` | `references/{type,core}/` のファイル名（`#` 以降は検査しない） |

### check.script
`{"script": "<name>.py", "args": [...]}`。`scripts/<script>` を実行（`--timeout` 既定 120 秒）。
- 判定は exit code のみ: `0` = pass（n/a 含む）、`1` = fail、`2` = unknown（判定不能・入力不正）。その他・異常終了・タイムアウトも unknown。
- stdout 1 行目 `PASS|FAIL|UNKNOWN: <要約>`、以降は根拠行。`simcheck.guard_result(ok, evidence)` が出力と exit code を返す（ok = True / False / None）。
- `<prefix>_check.py` は `--guard`（`simcheck.add_guard_arg`）で fail → 1、unknown → 2。
- 閾値は thresholds.json のキー（`simcheck.load_thresholds`）。ルール・スクリプトに経験的数値を埋めない。

placeholder（args・`file` で展開。展開不能は unknown）:

| placeholder | 内容 |
|---|---|
| `{exp_dir}` `{workspace}` | exp ディレクトリ / `experiments/` の親 |
| `{job_dir}` `{run_dir}` | 対象 job / その最新 run（scope=job/run） |
| `{params.<key>}` | job.yaml の `params.<key>`（scope=job/run） |
| `{meta.<ドットパス>}` | metadata.yaml の値（全 scope） |

scope=exp で `{job_dir}` `{run_dir}` `{params.*}` を使うと lint ERROR。

### check.manual
`{"manual": "<何を確認して ack するか>"}`。ack が無い間は unknown。自動化できないものだけに使う。

### check.builtin
`{"builtin": "<name>"}`。名前は `simguard.py` の定義（core ルール用。種別ルールは主に `phys.*`）。

`phys.<kind>`（宣言的な物理的妥当性判定、`physical-validity.md`）の共通引数:

| 引数 | 内容 |
|---|---|
| `file` | placeholder・glob 可。一致全ファイルを評価し 1 つでも fail なら fail、0 件は unknown |
| `columns` | 列名リスト |
| `tol` | thresholds キーまたは数値。`tol_mode`: `abs`（既定）/ `rel` |
| `when` | `{"meta": <パス>, "equals"\|"in"\|"exists": ...}`。不成立なら n/a（pass） |
| `min` `max` | 境界。物理法則で決まる値（0, 1）のみリテラル |
| `min_key` `max_key` / `min_meta` `max_meta` | 境界を thresholds キー / metadata パスで指す |
| `min_exclusive` `max_exclusive` | 境界値自体を違反にする |

| kind | 判定 | 追加引数 |
|---|---|---|
| `finite` | NaN/inf なし | — |
| `range` | 全値が境界内 | 境界 |
| `nonneg` | ≥ 0 | `strict` |
| `sum_to` | 行ごとの列和 = `target` ± tol | `target`（既定 1） |
| `balance` | 相対収支誤差 ≤ tol | `in` `out` `acc`, `per_row`, `time` |
| `monotone` | 単調（逆行の相対量 ≤ tol） | `direction`, `time` |
| `regime` | 無次元数が領域内 | 境界または `regime: "<名前>"`（`design.regime`） |
| `plausible` | QoI が範囲内。範囲未定義は unknown | `qoi: "<aim.qoi[].name>"` または min_key/max_key |

## 結果 `<exp_dir>/.guard/<gate>.json`
ルール × 対象の `status`（`pass | fail | unknown | ack | waived`）と `evidence`、評価時刻、ルールファイルの sha256、metadata.yaml / job.yaml / input の正規化フィンガープリント（ゲート通過後に正当に変わる項目は除く）。手で編集しない。

- `validate`: phase がゲートを越えているのに未実行・不合格なら ERROR、評価後に metadata/job/input が変わっていれば WARN（stale）。`--no-guard` で省略可。
- `status`: `guard: design=ok input=stale check=- analyze=-`（ok / NG / stale / 未実行 -）。
- hook `pbs_guard.py`（setup が `.simwb/hooks/` に配置。`--checks submit,delete`）: `.guard/input.json` が無い・不合格・stale の qsub を拒否。

## ack と waiver
metadata.yaml `guardrails` に追記する。

| 種類 | 用途 | 必須キー |
|---|---|---|
| `acks[]` | manual ルールを人が確認した記録 | `id`, `by`, `date`（`note` 推奨）、`target` 省略 = 全対象 |
| `waivers[]` | error の fail/unknown を理由付きで許容（status = `waived`） | `id`, `reason`, `by`, `date`, `target` |

- `target`: `exp` / job id / `<job>/runs/<n>`。必須キーが欠けた記録は無効。
- waiver は README 判断ログに rule id と理由を書く（無いと WARN）。
- ack・waiver はフィンガープリント対象外（追加後に `guard` を再実行）。会話だけで済ませずファイルに記録する。
- ユーザーが確認していない manual ルールを代わりに ack しない。
- `core.design.question_single` は `design-aim` での question の承認を ack として記録する（`guardrails.acks`）ので、design ゲートで再確認しない。

## 書き方の指針
1. 注意事項は可能な限り script / builtin にする。数値基準は thresholds キー、物理定数（0, 1）のみリテラル。
2. 自動化できない判断だけ `manual`。文言は確認内容を具体的に書く。
3. 該当しないなら n/a の pass、対象があるのに読めないなら unknown。
4. 1 ルール 1 事項。severity は、間違うと結果が無意味になるなら error、注意喚起なら warn。
5. 新しい注意事項は種別の md（理由と対処）と `guardrails.json`（実行）の両方に書き、rule id / `ref` で相互に指す。
6. build の lint が id・prefix・check 形式・script/ref/閾値キーの実在を検査する。
7. 判定はジョブに入れずゲートで実行する。

core の組み込みルールは `core/guardrails.json` を参照。
