# 単位の判断: exp / job / run

迷ったら「1 つの問い → 1 exp、比較表の 1 行 → 1 job、1 回の qsub → 1 run」。判断は README 判断ログと `design.notes` に残す。種別ごとの例は `references/type/plan.md`。

## 定義

| 単位 | 1 つと数えるもの | 次の単位になる条件 | 記録 |
|---|---|---|---|
| exp | 1 つの比較（1 つの問い・QoI と判定基準・fixed） | 問い・QoI・判定基準・fixed・vary の軸が変わる | `metadata.yaml` |
| job | vary の 1 水準 = QoI の 1 データ点を作る最小の独立計算。seed 違いも別 job | vary の値または seed が変わる | `job.yaml` |
| run | job の 1 回の投入（配列ジョブなら 1 要素）。条件は不変 | 再投入（fix / extend / rerun）、多段の walltime 分割の次の段 | `job.yaml: runs[]` |

- exp ⊃ job ⊃ run。run が job の条件を変えたら別 job。job の結果 = 最新の合格 run。過去 run は診断履歴。

## 判断軸（上から）
1. 問い・QoI・判定基準・fixed が変わる → exp を分ける（前の成果が前提なら `depends_on`）。
2. QoI の 1 データ点を作る最小の独立計算が job。
3. seed・独立試行 → 下記。
4. 多段計算 → 下記。
5. 複数 job が使う成果物 → 下記。
6. 収束試験・キャリブレーション → `kind: convergence / calibration` の exp、job = 水準。採用値は `conclusion.adopted`、下流の `design.fixed` / `params` と一致させる（`core.input.adopted_match`）。`phases.md`。
7. 同型 job を大量に流す → 配列ジョブ可。
8. 再投入 → 下記。
9. 別種別（コード）をまたぐ → 種別ごとに exp を分け、下流が上流を `depends_on` + `design.inputs_from`。上流が check を通過してから下流 input へ。

### seed・独立試行
- seed 1 つ = 1 job（`params` と `seed`）。V3（seed 間）は `verification.exp_level`。run の連番で seed を変えない。
- 例外: 1 回の計算内で独立試行が得られる（時間平均・多数粒子）場合は同じ job。V3 は job 内統計で評価し、判断ログに書く。
- seed 集合を条件間で揃えるかは `design.notes`。

### 多段計算
- 1 データ点のための連鎖は同じ job 内。段ごとに job を分けない。
- walltime に収まれば 1 run。超える / 段ごとに資源が違うなら依存ジョブで複数 run（各 run に `stage`）。
- 段の成果物を複数 job が共有するなら、その段を job から切り出す（次項）。

### 共有成果物
同一 exp 内は参照 job が作り、他 job は成果物を参照（パス + sha256 を `system.sources`）。複数 exp にまたがるなら作った exp を `depends_on`、成果物は `design.inputs_from`（コピーしない）。
- 共有すると条件間の差の検出力が上がるが一般性は下がる。job ごとに作ると生成ばらつきを seed 間 SE に含められるがコストが増える。
- 共有成果物を変更したら、使う job は新 run か新 exp。QoI に影響する成果物は作った側で収束・平衡化の検証を済ませる。

### 配列ジョブ
1 要素 = 1 job の 1 run。`pbs_id` は要素 ID まで、`exit_status` は要素ごと。要素ごとの失敗は、その job に新 run を作る（配列全体を再投入しない）。1 job 内の多数の小計算を配列にするなら配列全体 = 1 run。

### 再投入

| 事象 | 扱い |
|---|---|
| extend / fix / rerun | 同じ job の新 run（extend は `restart_from`） |
| 多段の次の段 | 同じ job の新 run、`stage` を記録 |
| 物理・数値条件の変更 | 新 job（比較の範囲内）または新 exp |
