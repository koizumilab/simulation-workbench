# Phase モデル（全種別共通）

1 exp = 1 比較（単位は `units.md`）。`metadata.yaml: phase` が現在地。記録は `record-experiment` が担い、phase の区切りで metadata 更新・判断ログ追記・`simwb.py validate` を行う。

| # | phase | skill | 完了条件 | 成果物 |
|---|---|---|---|---|
| P1 | aim | plan-experiment | 問い・QoI・許容差・判定基準が確定 | `aim` |
| P2 | system | plan-experiment | 対象系・モデル・パラメータ出典が確定 | `system` |
| P3 | design | plan-experiment | vary/fixed/job 一覧/必要な検証レベル/依存 exp が確定 | `design`, `verification.required`, `job.yaml` |
| P4 | input | prepare-inputs → verify-inputs | 全 job の input と `submit.sh` が揃い点検合格 | `jobs/<job>/` |
| P5 | run | run-jobs | 全 job が終了 | `runs[]`, `runs/<n>/` |
| P6 | check | verify-results | 全 job が要求検証レベルに合格 | `verification` |
| P7 | analyze | discuss-results | 判定基準に対し結論が出た | `analysis/`, `conclusion` |

`phase` の値: `aim | system | design | input | run | check | analyze | done`。phase を飛ばさない。P6 未合格の job を P7 で使わない。

## 戻り遷移
check からの戻りは `failure.action`（`failures.md`）で決まる。

| 戻り | 条件 |
|---|---|
| check → run (extend) | 統計・時間の不足。同じ input で新 run を restart |
| check → input (fix) | input・スクリプト・資源の誤り。原因を `failure` / `diagnosis` に記録して新 run |
| check → run (rerun) | 一過性の障害。input を変えず新 run |
| check → design (redesign) | 離散化・系サイズ・設計の欠陥。比較の範囲内なら job 追加、対象が変わるなら新 exp |
| analyze → aim | 新しい問いは新 exp を作り `depends_on` で参照。既存 exp は変更しない |

## exp の kind

| kind | 比較の対象 |
|---|---|
| `convergence` | 数値パラメータの水準 |
| `calibration` | モデルパラメータ vs 参照値 |
| `comparison` | 物理条件・材料・モデル |

本番 `comparison` は、使う数値パラメータを保証する `convergence` exp を `design.depends_on` で参照する。参照できなければ同じ exp 内に最小限の収束確認 job を含め `design.notes` に書く。

## ゲート
phase を越える前に `simwb.py guard <exp_dir> --gate <gate>` を通す（`guardrails.md`）。比較で変えるのは `design.vary` のみ。fixed を途中で変えたら別 exp。
