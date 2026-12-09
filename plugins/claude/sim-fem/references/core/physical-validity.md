# 物理的妥当性（全種別共通の観点）

正常終了・収束と物理的妥当性は別。定義域外の値・保存則違反・想定外の regime の結果は使えない。以下 10 観点を確認し、自動化できるものはガードレール（`guardrails.md` の `phys.*`）にする。種別の具体例は `references/type/check.md`、実行ルールは `references/type/guardrails.json`。

| # | 観点 | 検査 | 層 |
|---|---|---|---|
| ① | 有限性（NaN/inf なし） | `phys.finite` | V0/V1 → numerical/nan |
| ② | 定義域（正値・分率 ∈ [0,1] など） | `phys.range` / `phys.nonneg` | V5 → physical/nonphysical |
| ③ | 和の制約 | `phys.sum_to` | 同上 |
| ④ | 保存・収支 | `phys.balance` | V5 → physical/conservation |
| ⑤ | 熱力学第二法則 | `phys.monotone` / `phys.nonneg` / 種別スクリプト | V5 → physical/nonphysical |
| ⑥ | 対称性・不変性 | `phys.range` / 種別スクリプト | 同上 |
| ⑦ | 極限・漸近（解析解との一致） | 種別スクリプト | V6 → physical/nonphysical |
| ⑧ | 無次元数の領域 | `phys.regime`（`design.regime`） | V5 → physical/nonphysical |
| ⑨ | 桁・範囲 | `phys.plausible`、`core.analyze.qoi_plausible` | V5/V6 → physical/nonphysical |
| ⑩ | 実験・参照との比較 | V6、`check` の manual | V6 → physical/nonphysical |

- V5（①–⑥, ⑧, ⑨）と V6（⑦, ⑩）の区別は `verification.md`。分類は `failures.md`。
- V5/V6 fail は多くが `redesign`。数値起因と物理起因は上流の層から否定して切り分ける。

## 設計時に決める
- `aim.qoi[].plausible_range: [lo, hi]` と `plausible_source`。`core.design.plausible_declared`（warn）が記録を促し、`core.analyze.qoi_plausible`（error）が `analysis/qoi.csv`（QoI 名を列名にした表。1 QoI なら `value` 列可）を判定する。
- `design.regime: {<無次元数名>: [lo, hi]}`。種別ルールが `phys.regime` で参照する。

## ルールの書き方
- 物理法則で決まる値（0, 1）だけリテラル。許容差・経験的範囲は thresholds.json のキー。適用条件は `when`。引数は `guardrails.md`。
- 表の読み込みは `simcheck.read_table`。種別固有書式は種別側で表にしてから渡す。
- CLI: `uv run python scripts/simcheck.py phys <kind> <file> --columns ...`（exit 0/1/2）。
