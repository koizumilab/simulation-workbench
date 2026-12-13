# simulation-workbench

シミュレーションを **exp（1 つの比較）** 単位で、目的設定 → 対象系 → 条件設計 → input → OpenPBS 実行 → 検証 → 解析 と進めるためのプラグイン集。Claude Code 用（`plugins/claude/`）と Codex 用（`plugins/codex/`）を別々のプラグインとして公開する。

| プラグイン | 種別 | 対応コード |
|---|---|---|
| `sim-dft` | DFT（第一原理計算） | VASP, Quantum ESPRESSO |
| `sim-md` | MD（分子動力学） | LAMMPS, GROMACS |
| `sim-dem` | DEM（離散要素法） | LIGGGHTS, YADE, EDEM |
| `sim-fem` | FEM（有限要素法） | Abaqus, FEniCS, MOOSE |
| `sim-cfd` | CFD（数値流体力学） | OpenFOAM, Fluent |
| `sim-phasefield` | Phase Field | MOOSE, PRISMS-PF, 自作コード |
| `sim-ca` | CA（セルオートマトン凝固組織） | ExaCA |

## インストール
| | Claude Code | Codex |
|---|---|---|
| プラグイン | `plugins/claude/sim-<type>/` | `plugins/codex/sim-<type>/` |
| marketplace | `.claude-plugin/marketplace.json` | `.agents/plugins/marketplace.json` |
| 違い | サブエージェント `sim-<type>-checker` | なし |
| hook | プラグインに同梱しない。setup（`scripts/simsetup.py hooks`）が `.simwb/hooks/` と `.claude/settings.json` に配置 | 同 `.codex/hooks.json`（`/hooks` で review・trust が必要） |

```
# Claude Code
/plugin install sim-dft --marketplace koizumilab/simulation-workbench

# Codex
codex plugin marketplace add koizumilab/simulation-workbench
codex plugin add sim-dft@simulation-workbench
```

## 記録の構成
```
properties/<system>.csv         # 物性値（exp 横断、出典付き。references/core/properties.md）
experiments/
  README.md                    # exp 一覧（simwb.py index）
  exp_<YYYYMMDD>-<slug>/
    metadata.yaml              # 機械用の正本
    README.md                  # 人間用の記録（目的・判断ログ・結果・結論）
    jobs/<job>/job.yaml        # パラメータ・投入履歴・検証判定
    jobs/<job>/runs/<n>/       # 1 回の投入の出力
    analysis/
    .guard/<gate>.json         # ガードレールの評価結果（simwb.py guard が生成）
```

## 使い方
スキル名は `<verb>-<object>`。全プラグインが同じスキル一式を持ち、プラグイン名で区別される（Claude Code では `sim-dft:design-aim` のように表示）。入口は `route-experiment` で、exp の phase を見て次のスキルに振り分ける。

| phase | スキル | 成果物 |
|---|---|---|
| setup（exp の外） | `setup-environment` | `environment.yaml` |
| aim 目的 | `design-aim` | `metadata.yaml: aim` |
| system 物性・対象系 | `collect-properties` → `define-system` | `properties/<system>.csv`, `metadata.yaml: system` |
| design 条件設計 | `design-conditions` | `metadata.yaml: design`, `jobs/<job>/job.yaml` |
| input 作成 | `prepare-inputs` | `jobs/<job>/` の input と `submit.sh` |
| input 点検 | `verify-inputs` | 点検結果、`job.yaml: status: ready` |
| run 実行 | `run-jobs` | `job.yaml: runs[]` |
| check 検証 | `verify-results` | `job.yaml: verification`, `metadata.yaml: verification.exp_level`（V0–V7） |
| analyze 解析 | `discuss-results` | `analysis/`, README 結果・結論 |
| 記録（全 phase） | `record-experiment` | metadata.yaml / README.md / job.yaml の作成・更新・検査、`experiments/README.md` |

詳しい手順・ユーザーへの確認・コマンドは [docs/usage.md](docs/usage.md)。

exp / job / run の単位の判断（seed・多段・配列）は `core/references/units.md`。

検証レベル: V0 正常終了 / V1 反復収束 / V2 離散化収束 / V3 統計収束 / V4 系サイズ / V5 保存則・物理整合 / V6 validation / V7 再現性。種別ごとの違いは [docs/phase-transitions.md](docs/phase-transitions.md)。

## ガードレール
種別ごとの注意事項（擬ポテンシャル/力場の妥当性、元素の組合せで変わる条件、上流成果物の受け渡し、物理的妥当性など）を、文書だけでなく**ゲートで実行されるルール**にしている。ゲートは design（design→input）・input（input→run）・check（check→analyze）・analyze（analyze→done）。`python3 scripts/simwb.py guard <exp_dir> --gate <gate>` が core の組み込みルール（`core/guardrails.json`）と種別のルール（`types/<type>/guardrails.json`）を評価し、`.guard/<gate>.json` に残す。error の fail/unknown はゲート不合格で、解除は修正か理由付き waiver（metadata.yaml `guardrails`、README 判断ログにも記載）。人の確認が要る `manual` ルールは ack を記録。input ゲート未合格・stale だと hook が qsub を拒否する。詳細は `core/references/guardrails.md`、物理的妥当性の共通観点は `core/references/physical-validity.md`。

補助スクリプト `scripts/simwb.py`（各プラグイン同梱）: 記録 `new-exp`, `new-job`, `status`, `validate`, `index`, `guard`（ゲート評価）, `render`（テンプレートへの params 差し込み） / 検証 `conv`（逐次細分化）, `gci`（Richardson/GCI）, `blockavg`（平衡化検出・ブロック平均。`--col` は列名または 0 始まりの番号）, `concat`（extend した run の時系列を時刻で連結）。判定値は `pass | fail | n/a | unknown`。fail の run は失敗の層（scheduler / resource / software / input / numerical / physical）を `runs[].failure` に記録し、次の遷移を決める。判定は結果確認時に実行し、ジョブには入れない。

## 共有ライブラリ
複数種別で共有するコードは `lib/<name>/`（`lammps` = md・dem、`thermal` = cfd・ca・phasefield）に置き、`types/<type>/type.json` の `libs` で選んだ種別にだけ同梱する。全種別共通の関数（統計・YAML/表の読み込み・物理的妥当性判定）は `core/scripts/simcheck.py`。種別ごとの「要確認」は [docs/open-questions/](docs/open-questions/README.md)。

## リリース
各プラグインはプラットフォームごとに独立した version を持つ。manifest（`plugins/claude/sim-<type>/.claude-plugin/plugin.json` / `plugins/codex/sim-<type>/.codex-plugin/plugin.json`）の `version` を上げて main に merge すると、タグ `claude-sim-<type>-v<version>` / `codex-sim-<type>-v<version>` と GitHub Release が自動で作られる。開発手順は [AGENTS.md](AGENTS.md)。
