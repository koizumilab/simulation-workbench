# PFHub ベンチマーク実施手順（exp 雛形）

`kind: calibration`（コード・モデル設定の妥当性確認）として 1 exp にする。本番 exp の `depends_on` に入れる。

## 手順
| # | 作業 | 記録先 |
|---|---|---|
| 1 | PFHub の該当ベンチマーク（https://pages.nist.gov/pfhub/benchmarks/）の仕様を**そのまま**取り込む: 自由エネルギー関数・パラメータ値・領域・境界・初期条件・終了時刻・提出する量（metric） | `system.sources`（URL・取得日・version） |
| 2 | 無次元系のまま実行（物理単位に換算しない）。パラメータ・初期条件の式を .i / 入力に転記し、転記後に PFHub の記述と 1 項ずつ照合 | job の input |
| 3 | 仕様が指定する metric を Postprocessor で出力（全自由エネルギー、組成、相分率、界面位置 など。**metric の定義は仕様に従う**） | `analysis/` |
| 4 | 数値パラメータを 3 水準以上で（Δx, Δt）。PFHub は解像度を指定しない問題が多い → V2 収束表を作る | `metadata.yaml: verification.exp_level.V2` |
| 5 | PFHub に掲載された他コードの結果（Results ページ）と比較: 同一 metric の時系列を重ね、差を数値で記録 | README の結果 |
| 6 | 乱数初期条件の問題は seed 間のばらつきも示す（V3） | job.yaml seed |

## 判定
- 合格基準は aim で先に決める（例: 全自由エネルギー曲線の最終値が参照の分布内、収束後の相対差 < tolerance）。PFHub は「正解」を 1 つ固定していない問題がある → 参照は複数コードの散らばりとして扱う。
- V6 の evidence には「ベンチマーク番号・version・比較した metric・差」を書く。

## 要確認
- ベンチマーク番号と内容の対応は PFHub 公式ページで確認する（本リポジトリの check.md の番号は参考値）。
- 結果の PFHub への提出形式（メタデータ + CSV）は公式の Contributing / 提出手順に従う。
