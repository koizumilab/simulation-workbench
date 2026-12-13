# Phase モデル（全種別共通）

1 exp = 1 比較（単位は `units.md`）。`metadata.yaml: phase` が現在地。記録は `record-experiment` が担い、phase の区切りで metadata 更新・判断ログ追記・`simwb.py validate` を行う。

| phase | skill（複数可） | 完了条件 | 成果物 |
|---|---|---|---|
| aim | design-aim | 問い・QoI・許容差・判定基準が確定 | `aim` |
| system | collect-properties, define-system | 物性値が CSV で verified、対象系・モデル・パラメータ出典が確定 | `properties/<system>.csv`, `system` |
| design | design-conditions | vary/fixed/job 一覧/必要な検証レベル/依存 exp/仮説が確定 | `design`, `verification.required`, `job.yaml` |
| input | prepare-inputs, verify-inputs | 全 job の input と `submit.sh` が揃い点検合格 | `jobs/<job>/` |
| run | run-jobs | 全 job が終了 | `runs[]`, `runs/<n>/` |
| check | verify-results | 全 job が要求検証レベルに合格 | `verification` |
| analyze | discuss-results | 判定基準に対し結論が出た | `analysis/`, `conclusion` |

**skill は高々 1 つの phase に属する**（1 skill = 1 phase。phase に複数 skill は属してよい）。phase に属さない skill は `route-experiment`（入口）と `record-experiment`（記録）のみ（`setup-environment` は exp の外の setup）。

**環境整備（setup-environment）** は exp の phase ではなく、ワークスペースに 1 つの前提工程（`environment.yaml`）。`metadata.yaml: phase` の値には含めない。step は S1 既存確認 → S2 調査（`simenv.py`）→ S3 整備案の承認 → S4 動作確認 → S5 記録。環境が変わったら再実行。

skill 内の手順は step（番号付き）で書く。phase の遷移は skill の完了時に行う（design-aim 完了で `system`、define-system 完了で `design`、design-conditions 完了で `input`）。

`phase` の値: `aim | system | design | input | run | check | analyze | done`。phase を飛ばさない。check 未合格の job を analyze で使わない。

## 戻り遷移
check からの戻りは `failure.action`（`failures.md`）で決まる。

| 戻り | 条件 |
|---|---|
| check → run (extend) | 統計・時間の不足。同じ input で新 run を restart |
| check → input (fix) | input・スクリプト・資源の誤り。原因を `failure` / `diagnosis` に記録して新 run |
| check → run (rerun) | 一過性の障害。input を変えず新 run |
| check → design (redesign) | 離散化・系サイズ・設計の欠陥。比較の範囲内なら job 追加、対象が変わるなら新 exp |
| design → system | 物性の追跡に失敗（`simprops.py check` が FAIL。CSV・`property_refs`・`assumptions` を直す） |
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
