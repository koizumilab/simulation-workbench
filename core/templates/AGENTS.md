# Simulation workspace

simulation-workbench（sim-* プラグイン）の規約で運用する。詳細は各プラグインの `references/core/`。

## 規約
- 1 exp = 1 比較（`experiments/exp_<YYYYMMDD>-<slug>/`）。正本は `metadata.yaml` と `jobs/<job>/job.yaml`、人間向けは `README.md`（判断ログ）。`conventions.md`
- phase を飛ばさない。`phases.md`
- job = vary の 1 水準、run = 1 回の投入（上書きしない）。`units.md`
- 実行は OpenPBS。一括 qdel 禁止。`pbs.md`
- ゲートは `simwb.py guard <exp_dir> --gate <gate>` に合格してから越える。input ゲート未合格だと hook が qsub を拒否する。`guardrails.md`
- `verification.required` を全 job で満たしてから解析する。差が数値不確かさを超えて有意。`verification.md`
- ユーザーの操作は最低限にする。ユーザーに求めるのは判断（waiver・manual の ack・資源投入の承認）だけで、作成・集計・判定・記録は agent が実行する。
- agent は作業ごとに適したツール（種別スクリプト・`simwb.py`・解析ライブラリ・サブエージェント）を使い分け、既存スクリプトで足りる処理を自前実装しない。実行は `uv run`。
- 判断は README の判断ログに残す。

## 解析コードの配置（Python / TypeScript）
- ワークスペースに解析・抽出・作図のコードを書くときは `src/` 配下に置く（アドホックなスクリプトを exp 直下に散らさない）。Python は `src/<package>/`、TypeScript は `src/` に。実行は `uv run python -m <package>.<module>`。
- Parquet の入出力は `src/utils/`（例 `src/utils/parquet.py`）に 1 か所だけ置き、他のコードはそこ経由で読み書きする。読みは DuckDB、書きは pyarrow（`conventions.md`「表データ」）。プラグイン同梱の `simcheck.read_parquet` / `simwb.py parquet` があればそれを呼ぶ（再実装しない）。
- DuckDB / pyarrow が未導入なら、ユーザーの承認を得て `uv add duckdb pyarrow` で導入する。

## hook
- hook（`pbs_guard.py`）はプラグインに同梱せず、setup が `.simwb/hooks/` に配置し、{{#claude}}`.claude/settings.json`{{/claude}}{{#codex}}`.codex/hooks.json`{{/codex}} の PreToolUse から呼ぶ（`simsetup.py hooks`）。
- プラグインを更新したら `uv run python <plugin>/scripts/simsetup.py hooks --workspace . --platform <p> --apply` で再配置する（配置済み version は `.simwb/hooks/VERSION`）。外すときは `--remove`。
{{#codex}}- Codex は `/hooks` で新規・変更された hook を review・trust するまで実行されない。再配置のたびに再 review。
{{/codex}}
`route-experiment` がルーター、記録は `record-experiment`。

## このワークスペース固有の設定
- PBS キュー:
- module:
- 既定の資源:
- 共有ポテンシャル/擬ポテンシャル/DB の場所:
