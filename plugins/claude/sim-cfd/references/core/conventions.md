# 記録の規約（experiments / exp / job / run）

## ディレクトリ

```
<workspace>/experiments/
  README.md                  # exp 一覧（simwb.py index が生成）
  exp_<YYYYMMDD>-<slug>/     # exp = 1 比較
    metadata.yaml  README.md
    jobs/<job-id>/           # job.yaml, submit.sh, input, runs/<n>/
    analysis/                # 解析スクリプト・図・表・verification/
    .guard/<gate>.json       # ガードレール評価結果（生成物。手で編集しない）
```

- slug は英小文字・数字・`-`。`job-id` は `j<2桁>-<短名>`（並び順 = 比較軸の順）。
- 単位の分け方は `units.md`。run ディレクトリは上書きしない。実行時の作業ディレクトリは `runs/<n>/`。

## 役割分担

| ファイル | 読み手 | 内容 |
|---|---|---|
| `metadata.yaml` | 機械 | 構造化された設定と判定（正本） |
| `README.md` | 人間 | 目的の背景・判断ログ・結果・結論（metadata の丸写しをしない） |
| `job.yaml` | 機械 | params・投入履歴・job 単位の検証判定（正本） |

README の表は正本から作る。記録の作成・更新は `record-experiment`。

## metadata.yaml

`templates/metadata.yaml` を正とする。

| キー | 内容 |
|---|---|
| `id`, `type`, `kind`, `phase`, `created`, `updated`, `owner`, `tags` | 識別・索引。`updated` は変更のたび更新 |
| `aim.question` | 検証する問い（1 文） |
| `aim.qoi[]` | `name`, `unit`, `tolerance`, `plausible_range: [lo, hi]`, `plausible_source` |
| `aim.decision` | 結論の判定基準 |
| `system` | 対象系（キーは `references/type/plan.md`・schema）。共通必須: `code.name`・`code.version`（未確認は `"unknown"`。比較は version が同じ exp 内のみ。design ゲート `core.design.code_version_fixed`）。物性: `properties_required`（bool、既定 true）・`properties_waiver_reason`（false の理由）・`properties_file`・`property_refs`・`assumptions`（`properties.md`） |
| `design.vary` / `design.fixed` | 変える条件 / 固定する条件 |
| `design.depends_on[]` | 前提とする exp id |
| `design.inputs_from[]` | 任意。上流成果物 `{exp, job, path}`（`exp` は `depends_on` に含める） |
| `design.regime` | 任意。`{<無次元数名>: [lo, hi]}`（`physical-validity.md`） |
| `design.jobs[]` | job id 一覧 |
| `design.pbs` | queue / select / walltime の既定 |
| `design.notes` | 任意。単位判断・例外の記録 |
| `verification.thresholds` | 任意。閾値の上書き（`verification.md`「閾値」） |
| `verification.required[]` | 必須検証レベル `V0`..`V7` |
| `verification.exp_level` | job をまたぐ判定（V2・V3・V4） |
| `conclusion` | `summary`, `verdict`, `next`。convergence/calibration は `adopted: {param: value}` |
| `guardrails.acks[]` / `waivers[]` | 確認・免除の記録（`guardrails.md`） |

## job.yaml

| キー | 内容 |
|---|---|
| `id`, `params`, `seed` | job id、vary の値（1 水準分）、乱数 seed（確率的計算のみ） |
| `status` | `planned \| prepared \| ready \| submitted \| running \| finished \| passed \| failed \| excluded` |
| `runs[].run` / `reason` | run 番号 / `initial \| fix \| extend \| rerun` |
| `runs[].restart_from` / `stage` | extend の元 run / 多段の段名 |
| `runs[].pbs_id` / `submitted` / `finished` | 投入情報 |
| `runs[].exit_status` / `resources_used` | `{walltime, mem, ncpus}` |
| `runs[].verdict` | `pass \| fail \| n/a \| unknown`（`verification.md`） |
| `runs[].failure` | fail の run のみ（`failures.md`） |
| `runs[].diagnosis` / `notes` | 症状 → 原因 → 確認 → 対処 / 備考 |
| `verification.<Lv>` | `{verdict, evidence}`（最新 run に対する判定） |

## schema（`references/type/schema.json`）

`simwb.py validate` が `system`（phase が design 以降）と `params`（job 登録後）を検査する（PyYAML 必須。無ければ WARN でスキップ）。

- JSON Schema の部分集合: `type`, `required`, `properties`, `enum`, `minimum`, `maximum`, `items`。他のキーは無視。違反は ERROR。
- `qoi_names` は `aim.qoi[].name` の推奨名。一覧外は WARN。
- `params` は job 1 つ分の値（`design.vary` のリストではない）。

## README.md（exp）

`templates/README.md` を正とする。判断ログは追記のみ: `YYYY-MM-DD [phase] 何を決めた・変えた — 理由（根拠ファイル）`。結論は冒頭「概要」にも 1–3 行で書く。

## 表データ（Parquet）
- 大きな表（時系列・統計用の抽出結果）は Parquet（`<name>.parquet`）で保存してよい。人が編集する表（物性値 CSV）は CSV のまま。
- 読み出しは `simcheck.read_table(path)`（拡張子 `.parquet` で DuckDB に切り替わる）か `simcheck.read_parquet(path, columns, where)`。自前で DuckDB を呼ばない。対話的な集計は `duckdb -c "SELECT ... FROM 'x.parquet'"` のインライン SQL でよい。
- 変換・書き込み: `uv run python scripts/simwb.py parquet <in.csv> [-o out.parquet]`。DuckDB（読み）・pyarrow（書き）は任意依存で、標準ライブラリのみの規約の例外（DFT の spglib と同じ）。
- 未導入なら読み出しは `ValueError`（check は exit 2 / `unknown`）で導入手順を示す。agent は `uv add duckdb pyarrow`（一時利用は `uv run --with duckdb --with pyarrow`）を提案し、**ユーザーの承認を得て**実行する。書き込みは pyarrow をプロジェクトの uv 環境に追加するのを推奨する。
- ワークスペースに Python / TypeScript の解析コードを書くときは `src/` 配下に置き、Parquet の入出力は `src/utils/` に分離する（ワークスペースの `AGENTS.md`「解析コードの配置」）。
- クラスタ等で導入できない環境では CSV で保存する（Parquet は必須ではない）。

## 記録の原則
- 判断は README 判断ログと metadata/job.yaml に残す（会話にだけ残さない）。
- 数値は単位付き。参照値は出典付き。コード・バージョン・入力データの名前とハッシュを `system` に記録。
- verdict は `pass | fail | n/a | unknown` のみ（`verification.md`「判定値」）。

## ユーザーへの確認
ユーザーの操作は最低限にする。作成・集計・判定・記録・既定値の選択は agent が実行し、判断ログに残す。確認してよいのは次だけ。
- **aim**: question・QoI・tolerance・decision（ユーザーしか決められない）。
- **design**: hypothesis（期待する結果と根拠）・vary/fixed。模式図・条件空間図を添えて 1 回にまとめる。aim・system は各 skill で承認済みのため再承認しない。design ゲートの `core.design.question_single` は design-aim の承認（ack 記録）で足りる。
- **物性値**: candidate の verified / rejected 判定、採用値の選択、仮定（`properties.md`）。報告の書き方は `reporting.md`。
- **manual ルールの ack と waiver**（`guardrails.md`）。agent が代わりに ack しない。
- **資源投入と不可逆操作**: qsub・再投入・qdel。1 回の投入単位でまとめて承認を得る。
- **結論を左右する変更**: `fixed` の変更（新 exp）、tolerance・閾値の変更、job の excluded、物理的妥当性の違反を許容する判断、phase を飛ばす依頼。理由を添えて承認を得、判断ログに残す。
- **自動判定できず、ログ・出力でも確定できない項目**。

聞き方: 未定の論点を 1 回にまとめ、各論点は 1 文の問い・推奨案・根拠で示す。1 つずつ聞かない。ツールで調べられることは聞かない。
