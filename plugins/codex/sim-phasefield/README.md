# sim-phasefield（Codex 用）

Phase Field（フェーズフィールド法）シミュレーションを exp（1 比較）単位で進めるプラグイン。対応コード: MICRESS, MOOSE, PRISMS-PF, OpenPhase, 自作コード, その他。

## インストール
```
codex plugin marketplace add koizumilab/simulation-workbench
codex plugin add sim-phasefield@simulation-workbench
```

> このディレクトリは `scripts/build.py` の生成物。編集は `core/` と `types/phasefield/` で行う（`.codex-plugin/plugin.json` を除く）。

| スキル | phase | 役割 |
|---|---|---|
| `setup-environment` | setup | 実行環境の調査・整備・記録（environment.yaml。exp の外） |
| `route-experiment` | - | 入口。exp の phase から次のスキルを選ぶ |
| `design-aim` | aim | exp 作成・目的（問い・QoI・許容差・判定基準）の確定 |
| `collect-properties` | system | 物性値を文献から集め、物性値 CSV に candidate で記録・承認 |
| `define-system` | system | CSV の verified 行から採用値を選び system を確定（出典・仮定の記録） |
| `design-conditions` | design | vary/fixed・仮説・job 一覧・検証レベルの設計と design ゲート |
| `prepare-inputs` | input | input と submit.sh の作成 |
| `verify-inputs` | input | input 投入前の点検（dry-check・job 間差分・小規模試験） |
| `run-jobs` | run | OpenPBS 投入・監視・再投入 |
| `verify-results` | check | 検証 V0–V7・診断 |
| `discuss-results` | analyze | 比較・不確かさ・結論 |
| `record-experiment` | - | 記録: metadata.yaml / README.md / job.yaml の作成・更新・検査 |

- hook: プラグインには同梱しない。`scripts/simsetup.py hooks` がプロジェクトの `.simwb/hooks/` と `.codex/hooks.json` に配置する（Codex の `/hooks` で review・trust が必要）
- 参照: `references/core/`（共通規約・検証）, `references/type/`（Phase Field（フェーズフィールド法）固有）
