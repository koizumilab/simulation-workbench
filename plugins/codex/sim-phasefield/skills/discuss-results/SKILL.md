---
name: discuss-results
description: Phase Field（フェーズフィールド法）シミュレーションの結果を解析し、job 間の比較・数値不確かさ・判定基準に基づく結論を README.md と metadata.yaml にまとめる（analyze）。QoI の抽出、比較表・図の作成、有意差の判定、結論と次の exp の提案に使う。
---

# discuss-results（analyze）

> 相対パスはこの SKILL.md のあるディレクトリ基準。コマンド実行時は絶対パスに直す。

## 読むもの
- `../../references/core/reporting.md`, `../../references/core/comparison.md`, `../../references/core/verification.md`（不確かさの合成）
- `../../references/core/physical-validity.md`, `../../references/core/guardrails.md`
- `../../references/type/analyze.md`

## 手順
1. 全 job が passed / excluded か確認（excluded は理由が判断ログにあること）。
2. 最新 run から QoI を抽出し `analysis/qoi.csv` に保存（再実行可能に）。
3. 各 QoI に数値不確かさ u を付与（V2–V4 は依存 exp を引用）。
4. 各 QoI が `aim.qoi[].plausible_range` 内か確認（範囲外は妥当性を再確認するまで結論にしない）。
5. 差 Δ と U で有意性を判定し、表と png 図を `analysis/` に保存する。README の「所見」を結果・原因・考察のセットで、`design.hypothesis` との一致/不一致を明示して書く（`reporting.md`）。結論・次の exp・概要も書く。会話でも結果・原因の図（`![](analysis/…png)`）を埋め込んで報告する。
6. **analyze ゲート**: `uv run python ../../scripts/simwb.py guard <exp_dir> --gate analyze` に合格してから `phase: done`。
7. record: `conclusion` と `phase: done`、判断ログ、`validate`、`index`。新しい問いは `design-aim` で新 exp。
