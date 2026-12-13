# 使い方

## 前提
- 実行は `uv`、Python 3.14 以上。スクリプトは標準ライブラリのみ（クラスタに追加インストール不要）。
- 計算は OpenPBS。ワークスペースは 1 つのディレクトリ（`experiments/` を作る場所）。

## 1. インストール
種別ごとに 1 プラグイン。使う種別だけ入れる（複数可。`sim-dft:design-aim` のようにプラグイン名で区別される）。

```
# Claude Code
/plugin install sim-dft --marketplace koizumilab/simulation-workbench

# Codex
codex plugin marketplace add koizumilab/simulation-workbench
codex plugin add sim-dft@simulation-workbench
```

種別: `sim-dft` `sim-md` `sim-dem` `sim-fem` `sim-cfd` `sim-phasefield` `sim-ca`。

## 2. 始める
ワークスペースで agent に目的を伝えるだけでよい。スキル（`route-experiment`）が phase を判定して担当スキルに振り分ける。

```
sim-md で、温度 300 K と 400 K の拡散係数を比較したい
続きをやりたい            # 再開: phase != done の exp を探して続ける
```

初回は `setup-environment`（exp の外、ワークスペースに 1 つ）が環境を整える。`AGENTS.md`（ワークスペース規約、PBS キュー・module・資源の既定を記入する欄あり）も作られる。

1. **plan 提示（dry-run）**: `uv run python scripts/simsetup.py run --workspace <ws> [種別固有 option] --show-scripts`。環境調査（PBS・module・GPU・MPI）の結果と、書く予定のファイル・生成するビルド/smoke スクリプトを表示。何も書かない。種別固有の必須 option（CA は `--exaca-version <tag> --kokkos-version <tag>`）は未指定だと exit 2。
2. **承認**: hook 設定ファイル（`.claude/settings.json` / `.codex/hooks.json`。既存の設定は保持、`--remove` で戻せる）の変更とビルド・smoke の実行可否をまとめて 1 回。
3. **apply / hook 配置**: `simsetup.py run ... --apply`（`environment.yaml`・`.simwb/hooks/`・hook 設定・`.simwb/setup/*.sh` を書く。ビルド・投入はしない）。`--execute` は別指定。
4. **smoke test**: 生成された `.simwb/setup/*.sh` を実行（または承認のうえ `--apply --execute`）し、結果を `environment.yaml`（`smoke_test`）に記録。`passed` になるまで資源・領域サイズを決めない。

Codex では hook を `/hooks` で review・trust する必要がある（trust するまで hook は実行されない）。

## 3. 流れと、ユーザーが答えること
agent が作成・集計・判定・記録を行う。ユーザーに聞かれるのは次だけ（`core/references/conventions.md`「ユーザーへの確認」）。

| phase | スキル | agent がすること | ユーザーが答えること |
|---|---|---|---|
| aim | `design-aim` | exp 作成、aim の整理 | **aim**（question・QoI・tolerance・decision） |
| system | `collect-properties` → `define-system` | 物性値の文献探索・`properties/<system>.csv` への記録、system の確定 | **物性値の要否**（`design-aim`。不要なら理由付きで `properties_required: false`）、**物性値の承認**（candidate → verified/rejected）、採用値・仮定 |
| design | `design-conditions` | vary/fixed・job の設計、design ゲート | **hypothesis**（期待する結果と根拠）、vary/fixed |
| input | `prepare-inputs` → `verify-inputs` | input・`submit.sh` 作成、点検、小規模試験、input ゲート | manual ルールの ack / waiver |
| run | `run-jobs` | qsub、監視、`runs[]` 記録、再投入 | **投入の承認**（job 一覧・資源見積もりをまとめて 1 回） |
| check | `verify-results` | V0–V7 判定、失敗の分類・診断、check ゲート | ログで確定できない項目、manual ack |
| analyze | `discuss-results` | QoI 抽出、不確かさ、比較表・図、結論、analyze ゲート | なし（結論を左右する変更は承認） |

結論を左右する変更（`fixed` の変更、tolerance・閾値の変更、job の excluded、物理的妥当性の違反の許容、phase 飛ばし）は理由を添えて承認を求められ、判断ログに残る。

## 4. ゲート
phase の境界（design / input / check / analyze）でガードレールが評価される。合格しないと次へ進まない。

```
uv run python scripts/simwb.py guard <exp_dir> --gate <gate>
```

- 結果は `.guard/<gate>.json`。error の fail/unknown は不合格。
- 解除は修正か、理由付き waiver（`metadata.yaml: guardrails`、README の判断ログにも記載）。
- input ゲートが未合格または stale（評価後に変更）だと、配置済みの hook が `qsub` を拒否する（hook は setup が配置。プラグイン更新時は `simsetup.py hooks --apply` で再配置）。
- 詳細: `core/references/guardrails.md`。

## 5. 記録
```
properties/<system>.csv         # 物性値（exp 横断、出典付き）
experiments/
  README.md                    # exp 一覧
  exp_<YYYYMMDD>-<slug>/
    metadata.yaml              # 機械用の正本
    README.md                  # 判断ログ・結果・結論
    jobs/<job>/job.yaml        # パラメータ・投入履歴・検証判定
    jobs/<job>/runs/<n>/       # 1 回の投入の出力
    analysis/
    .guard/<gate>.json
```
正本は `metadata.yaml` / `job.yaml`。判断は README の判断ログに追記する（会話にだけ残さない）。

## 6. 直接実行するコマンド
通常は agent が実行する。手で確認・修復するとき用（プラグインルートで実行）。

| 目的 | コマンド |
|---|---|
| exp の状況一覧 | `uv run python scripts/simwb.py status [<exp_dir>] [--no-qstat]` |
| 記録の検査 | `uv run python scripts/simwb.py validate [<exp_dir>]` |
| 一覧の更新 | `uv run python scripts/simwb.py index` |
| exp / job 作成 | `simwb.py new-exp <slug>` / `simwb.py new-job <exp_dir> <job-id> --param k=v [--seed N]` |
| ガードレール評価 | `simwb.py guard <exp_dir> --gate <gate>` |
| 結果の一次判定 | `uv run python scripts/<prefix>_check.py jobs/<job>/runs/<n>`（stdout が `job.yaml: verification` に貼れる YAML。fail で exit 1） |
| 収束・不確かさ | `simwb.py conv` / `gci` / `blockavg` / `concat` |

負値の引数は `--opt=-1` の形で書く。

### 既存 exp の移行
旧構造の `metadata.yaml`（`aim.hypothesis`、`system.code_version` など）は `validate` が WARN を出す。`record-experiment` の移行手順に従い、agent が次を行う。

1. `simwb.py migrate <exp_dir>`（dry-run: 差分と手動項目を表示。何も書かない）
2. 承認後 `migrate <exp_dir> --apply`（`metadata.yaml.pre-migrate` に退避。コメント・並びは保つ。README 判断ログに 1 行追記）
3. 自動化しない項目（`problem_type: single_melt_pool` の対応、`fluid.properties_ref` の統合、物性 CSV、hook 配置 `simsetup.py hooks --apply`）は表示のみ。ユーザーは判断だけ行う。

物性 CSV を急がない過去 exp は、`core.system.property_traced`（UNKNOWN）を waiver で免除できる。

## 7. 規約の置き場所
- 概念（phase・exp/job/run・検証 V0–V7・失敗の型・ガードレール・OpenPBS）: プラグインの `references/core/`
- 種別固有（計画・input・実行・検証・解析）: `references/type/`
- 種別間の違い: [phase-transitions.md](phase-transitions.md)
- 開発者向け: リポジトリの `AGENTS.md`
