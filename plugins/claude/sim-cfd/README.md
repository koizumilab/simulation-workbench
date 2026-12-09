# sim-cfd（Claude Code 用）

CFD（数値流体力学）シミュレーションを exp（1 比較）単位で進めるプラグイン。対応コード: FLOW-3D, OpenFOAM, ANSYS Fluent, その他有限体積/LBM コード。

## インストール
```
/plugin install sim-cfd --marketplace koizumilab/simulation-workbench
```

> このディレクトリは `scripts/build.py` の生成物。編集は `core/` と `types/cfd/` で行う（`.claude-plugin/plugin.json` を除く）。

| スキル | 役割 |
|---|---|
| `route-experiment` | 入口。exp の phase から次のスキルを選ぶ |
| `plan-experiment` | P1 目的・QoI → P2 対象系 → P3 条件設計 |
| `prepare-inputs` | P4 input と submit.sh の作成 |
| `verify-inputs` | P4 投入前の点検（dry-check・job 間差分・小規模試験） |
| `run-jobs` | P5 OpenPBS 投入・監視・再投入 |
| `verify-results` | P6 検証 V0–V7・診断 |
| `discuss-results` | P7 比較・不確かさ・結論 |
| `record-experiment` | 記録: metadata.yaml / README.md / job.yaml の作成・更新・検査 |

- エージェント: `sim-cfd-checker`（job 単位の V0/V1 判定、読み取り専用）
- hook: qsub 前の submit.sh 検査、一括 qdel の禁止（`hooks/hooks.json` → `scripts/pbs_guard.py`）
- 参照: `references/core/`（共通規約・検証）, `references/type/`（CFD（数値流体力学）固有）
