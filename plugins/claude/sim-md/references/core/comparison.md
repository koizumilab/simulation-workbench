# 比較と解析（analyze、全種別共通）

1 exp 内の job 間の比較。exp をまたぐ比較は対象外。報告の書き方は `reporting.md`。

## 手順
1. 入力: check 合格の job のみ。不合格は `status: excluded` にし理由を判断ログへ。
2. QoI を最新 run から再実行可能なスクリプトで抽出（`analysis/`）。手作業で転記しない。
3. 各 QoI に `u_num`（`verification.md`「数値不確かさの合成」）。V2–V4 は依存 exp を引用。
4. 基準 job との差 Δ と `U = 2 sqrt(u_a² + u_b²)`。`|Δ| > U` で有意。
5. `aim.decision` に照らして支持 / 不支持 / 判定不能を結論。
6. 記録: README、`conclusion`、`phase: done`、`validate`、`index`。

## 原則
- 表: job / vary / QoI ± u / Δ ± U / 判定。図（png）は `analysis/` に生データ・生成スクリプトと併置。
- vary 以外の差（交絡）は記録し影響を評価。外挿値と計算値は区別する。
- 判定不能は正当な結論。必要な追加 exp を提案する。
