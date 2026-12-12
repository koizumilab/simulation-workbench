# simulation-workbench（開発者向け）

シミュレーション用プラグイン集。種別ごとに 1 プラグイン（`sim-<type>`）を、**Claude Code 用と Codex 用で別々のプラグインとして**公開する。共通コアは各プラグインに同梱する。

## 構成
| パス | 内容 | 編集 |
|---|---|---|
| `core/skills/<skill>/SKILL.md` | スキルのテンプレート（`{{type}}`, `{{title}}`, `{{codes}}` を置換） | ✓ |
| `core/references/` | 共通規約: phase・exp/job/run・物性値 CSV（`properties.md`）・報告と図（`reporting.md`）・検証 V0–V7・失敗の型（`failures.md`）・ガードレール（`guardrails.md`）・物理的妥当性（`physical-validity.md`）・OpenPBS・比較 | ✓ |
| `core/guardrails.json` | 全種別共通の組み込みガードレール（`core.` 接頭辞）→ プラグインの `references/core/guardrails.json` | ✓ |
| `core/templates/` | environment.yaml（実行環境の正本）/ metadata.yaml / README.md（exp 記録）/ job.yaml / submit.sh / ワークスペース用 AGENTS.md | ✓ |
| `core/scripts/` | `simwb.py`（記録: new-exp/new-job/status/validate/index/guard/render/migrate（既存 exp の移行。既定 dry-run）、検証: conv/gci/blockavg/concat）, `simprops.py`（物性値 CSV と exp の追跡検査。`core.system.property_traced` と `define-system` が使う）, `simguard.py`（ガードレール実行器）, `pbs_guard.py`（hook）, `simsetup.py`（setup: hook 配置 `hooks`・`init-env`・`run`。変更系は既定 dry-run、`--apply` で実行。種別固有の手順は `types/<type>/scripts/<prefix>_setup.py` の `steps(info, args)`）, `simenv.py`（実行環境の調査。種別固有は `types/<type>/scripts/<prefix>_env.py` の `probe(info, args)`）, `simcheck.py`（種別 `*_check.py` と simwb の共通判定モジュール。YAML 読み込み `load_yaml`・表読み込み `read_table`・物理的妥当性 `phys_*`） | ✓ |
| `core/agents/` | サブエージェント（Claude 版のみ） | ✓ |
| `lib/<name>/` | 複数種別で共有するライブラリ（`*.py` → プラグインの `scripts/`、`*.md`・`*.json` → `references/lib/`）。`types/<type>/type.json` の `"libs": ["<name>"]` を書いた種別にだけ同梱（現在: `lammps` = md・dem、`thermal` = cfd・ca・phasefield） | ✓ |
| `types/<type>/` | `type.json` と種別固有の `overview/plan/input/run/check/analyze.md`、任意で `setup.md`（setup-environment が読む環境整備）、`skills/<name>/SKILL.md`（種別固有スキル） | ✓ |
| `types/<type>/guardrails.json` | 種別のガードレール（id は種別 prefix）→ プラグインの `references/type/guardrails.json` | ✓ |
| `types/<type>/thresholds.json` | 判定の閾値の既定 → プラグインの `references/type/thresholds.json` | ✓ |
| `types/<type>/schema.json` | metadata.yaml `system`・job.yaml `params`・推奨 QoI 名の schema → `references/type/schema.json` | ✓ |
| `types/<type>/scripts/*.py` | 種別固有スクリプト（ログ解析・抽出）→ プラグインの `scripts/` | ✓ |
| `types/<type>/templates/` | 種別固有テンプレート（input 雛形）→ プラグインの `templates/type/` | ✓ |
| `plugins/claude/sim-<type>/.claude-plugin/plugin.json` | Claude 版の version・description（リリースの起点） | ✓ |
| `plugins/codex/sim-<type>/.codex-plugin/plugin.json` | Codex 版の version・description・interface（リリースの起点） | ✓ |
| `plugins/{claude,codex}/sim-<type>/` のその他 | 生成物 | ✗ |
| `.claude-plugin/marketplace.json`, `.agents/plugins/marketplace.json` | 生成物 | ✗ |
| `docs/phase-transitions.md` | 種別間の phase 遷移の比較（自動化スクリプト・ガードレール件数を含む） | ✓ |
| `docs/open-questions/` | 種別ごとの未確定事項（「要確認」の一覧。`scripts/open_questions.py` で生成） | ✓ |

exp / job / run の分け方の規約は `core/references/units.md`。

種別: `dft`, `md`, `dem`, `fem`, `cfd`, `phasefield`, `ca`。

## 作業手順
1. `core/` または `types/<type>/` を編集。
2. `uv run python scripts/build.py` で生成 → `uv run python -m unittest discover -s tests`（Python 3.14 以上、実行は uv。CI も同じ）。
3. 影響を受けるプラグインの manifest の `version` を上げて再 build。Claude 版と Codex 版の version は独立（片方だけの変更なら片方だけ上げる）。`core/` を変更した場合は両プラットフォームの全プラグインが対象。
4. 「要確認」を増減したら `uv run python scripts/open_questions.py` で再生成。
5. main に merge すると、release workflow が未作成のタグ `claude-sim-<type>-v<version>` / `codex-sim-<type>-v<version>` と GitHub Release を作る。

## 規約
- プラットフォーム差は `core/` のテンプレート内で `{{#claude}}…{{/claude}}` / `{{#codex}}…{{/codex}}` で書き分ける。Claude 版のみ: `agents/`（サブエージェント）。**hook はプラグインに同梱しない**（build の lint が `plugins/` の `hooks.json` を検出して失敗）。プロジェクトごとに `simsetup.py hooks` が `.simwb/hooks/` と `.claude/settings.json` / `.codex/hooks.json` に配置する（Codex は `/hooks` で review・trust が必要。プラグイン更新時は再配置）。
- スキル名は `<verb>-<object>`（例 `design-aim`, `verify-inputs`, `discuss-results`）。種別名は入れない。複数プラグインを同時に入れた場合はプラグイン名の名前空間（`sim-dft:design-aim`）で区別され、description に種別名を入れて選択を助ける。
- **skill は高々 1 phase に属する**（phase に複数 skill は可）。phase なしは `route-experiment`・`record-experiment` のみ（`setup-environment` は setup）。`scripts/build.py` の `SKILLS` と `core/references/phases.md` の表を一致させる（build の lint が検査）。
- スキルは「共通一式（`core/skills/`、全プラグインに入る）＋種別固有（`types/<type>/skills/<name>/SKILL.md`、任意）」。共通の枠組み・ゲートは core に置き、種別固有の中身は `references/type/`（`types/<type>/*.md`）と scripts/・templates/type/ に置く。種別ごとに手順そのものが違うスキルは、同名の `types/<type>/skills/<name>/SKILL.md` で共通版を置き換えるか、固有名の新スキルとして追加する。種別固有スキルの phase は `types/<type>/type.json` の `"skills": {"<name>": "<phase|none>"}` で宣言し、lint が検査する。README と lint は両方を扱う。
- version は semver。破壊的変更（metadata.yaml / job.yaml のスキーマ・ディレクトリ規約の変更）は minor 以上（0.x の間は minor）。
- スキル本文は手順とゲートに絞り、知識は `references/` に置く。SKILL.md からの参照は `../../references/...` の相対パス。
- 設計方針: ユーザーの操作は最低限（求めるのは判断と承認だけ）、agent は適したツールを使い分ける。スクリプトの実行は `uv run python`、負値の引数は `--opt=-1` 形式で書く（usage・md とも）。
- シェル・hook の command・生成スクリプトに埋め込む外部入力（version・パス・引数）は、形式を検証（不正なら exit 2 で何も書かない）したうえで `shlex.quote` を通す。
- スクリプトは Python 標準ライブラリのみ（クラスタ環境で追加インストール不要にするため）。例外は任意の外部依存（例: DFT の spglib による対称性判定）: import に失敗したら `unknown` を返し、ゲートで人の確認に回す（失敗扱い・必須化しない）。
- 複数種別で同じ処理を持たない。種別間で共有するコードは `lib/<name>/`（`type.json` の `libs` で選択同梱）、全種別共通のものは `core/scripts/simcheck.py`（統計の `summarize`・`t975`、`load_yaml`、`read_table` など）に置く。lib のスクリプト名は種別スクリプト・core と衝突させない（build が検査）。md も同様: 全種別共通の概念は `core/references/`、一部の種別で共通のものは `lib/<name>/*.md`（`references/lib/`）に 1 か所だけ置き、種別の md から参照する。
- 種別スクリプトは `types/<type>/scripts/<prefix>_*.py`（prefix: `dft` `md` `dem` `fem` `cfd` `pf`）。共有ヘルパー（`dft_common.py`, `md_common.py` など）を置いてよい。同ディレクトリの import は `sys.path.insert(0, <このファイルのディレクトリ>)` で行う。
- `<prefix>_check.py` は共通呼び出し規約に従う: `python3 scripts/<prefix>_check.py <run_dir> [options]` → stdout に job.yaml の `verification:` に貼れる YAML、fail があれば exit 1、入力不正は exit 2。verdict は `pass | fail | n/a | unknown` のみ（`core/references/verification.md`）。fail 時は `failure:` ブロック（`core/references/failures.md`）も出す。
- 種別スクリプトは `simcheck`（`core/scripts/simcheck.py`）を使う: `sys.path.insert(0, <このファイルのディレクトリ>)` の後 `import simcheck`。出力（`Verdict`/`Failure`/`emit`）・exit code・PBS 層の分類（`classify_pbs`）・閾値（`load_thresholds`）・schema 検証（`validate_schema`）を自前で実装しない。
- 閾値は `types/<type>/thresholds.json`、schema は `types/<type>/schema.json`（形式は `core/references/verification.md`「閾値」、`conventions.md`「schema」）。コードに閾値を埋め込まない。
- 判定はジョブ（`submit.sh`）に入れない。結果確認時（`verify-results`）に実行する。
- ジョブスクリプト名は `submit.sh` 固定（`pbs_guard.py` の対象）。
- テストは `tests/helpers.py` の `run_type_script(type, script, args)` で種別スクリプトを実行する（`core/scripts` と `lib/*/` を PYTHONPATH に追加）。lib・core の共通関数のテストは `tests/test_lib.py`。
- Claude/Codex の製品名をプラグイン名・スキル名に入れない。
- **注意事項はガードレール化する**。「X に注意」と md に書くだけにしない。`types/<type>/guardrails.json`（共通は `core/guardrails.json`）に、ゲート（design/input/check/analyze）で実行されるルールとして書く。新しい注意事項を足すときは **md と guardrails.json の両方**（md = 理由と対処、json = 実行。相互に rule id / `ref` で指す）。自動化できるものは `script`（判定スクリプト）か `builtin`（`phys.*` など）、できないものだけ `manual`。
- guardrails.json の形式: `{"rules": [{id, gate, severity: error|warn, summary, scope: exp|job|run, check: {script, args} | {manual} | {builtin, ...}, ref}]}`（`core/references/guardrails.md`）。判定スクリプトは **exit 0 = pass（n/a 含む）/ 1 = fail / 2 = unknown・入力不正**、stdout 1 行目 `PASS|FAIL|UNKNOWN: 要約`（`simcheck.guard_result`）。閾値は thresholds.json のキー（`tol` / `min_key` / `max_key`）、物理法則の定数（0, 1）だけリテラル可。placeholder `{exp_dir}` `{job_dir}` `{run_dir}` `{workspace}` `{params.<key>}` `{meta.<パス>}`。
- 評価は `python3 scripts/simwb.py guard <exp_dir> --gate <gate>`。結果 `.guard/<gate>.json`、ack/waiver は metadata.yaml `guardrails`、hook が input ゲートを qsub の前提にする。build の lint が id・接頭辞・check 形式・script/ref/閾値キーの実在を検査する。
- YAML は `simcheck.load_yaml` で読む（PyYAML 不要）。表（CSV/空白区切り）は `simcheck.read_table`。種別スクリプトで自前実装しない。基準 input への params 差し込みは `simwb.py render`（自前で実装しない）。
- 検証手法を追加するときは `core/references/verification.md` の V0–V7 のどれに当たるかを決め、`types/<type>/check.md` の該当節に書く。

## 今後の共通化候補
- Phase Field・CA の粒径・アーム間隔の統計、Scheil/てこ曲線（`pf_scheil.py`）の CA 側での利用。
- 各種別の簡易 YAML 読み込み（`dft_common.meta_*`、`cfd_common.flat_value`、`pf_guard.get` など）の `simcheck.load_yaml` への置換、表読み込みの `simcheck.read_table` への置換。
- `cfd_balance.py`・`fem_balance.py`・`pf_guard energy|mass` と builtin `phys.balance` / `phys.monotone` の重複整理。
- `simlammps.py` の `parse_log`（dem 系）と `lammps_scan`（md 系）の単一パーサ化。

## 新しい種別の追加
`types/<new>/type.json` と 6 つの md、`thresholds.json`、`schema.json`、`guardrails.json` を作り build。`docs/phase-transitions.md` の比較表に列を追加。
