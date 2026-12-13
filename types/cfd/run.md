# CFD: run

コマンド・module・バックエンド・資源の上限は `environment.yaml` と `setup.md` から取る（ここに値を埋め込まない）。GPU の有無で FLOW-3D の solver 起動・対応物理モデルが変わり得る（要確認）ため、同じ exp 内ではバックエンドを統一する。

ジョブスクリプトは `submit.sh`（`#PBS` と実行コマンド。判定は入れない）。job では params の差分だけ。

## 実行コマンド例
```bash
# OpenFOAM
decomposePar -force
mpirun -np <N> simpleFoam -parallel > log.simpleFoam 2>&1   # 定常
mpirun -np <N> pimpleFoam -parallel > log.pimpleFoam 2>&1   # 非定常
reconstructPar -latestTime
# Fluent
fluent 3ddp -g -t<N> -mpi=intel -cnf=$PBS_NODEFILE -i run.jou > fluent.log 2>&1
```
## FLOW-3D（**コマンド・ファイル名・オプションは実機で確認。書かない**）
| 段 | 内容 | 要確認（TODO） |
|---|---|---|
| 前処理 | prepin から格子・FAVOR・初期条件を作る | 起動コマンドと生成物の名前 |
| ソルバ | 前処理の出力を読んで時間発展 | 起動コマンド、並列数の指定方法（スレッド/MPI）、`ncpus` と一致させる |
| 出力 | 結果ファイル（flsgrf と呼ばれる系列の想定）、メッセージ/サマリー（時間刻み・反復の表）、履歴 | 実ファイル名。メッセージファイルを `cfd_check.py --log` に渡す（`cfd_patterns.py` の log_globs に登録） |
| 再開 | 再開データから続行する手順 | 再開データのファイル名・input 側の指定（TODO） |
| PBS | `submit.sh` での起動（module load・ライセンスのチェックアウト・標準出力のリダイレクト） | ライセンス失敗時のメッセージ（resource/license に分類） |
- ログを `run.log` に集め、`cfd_check.py jobs/<job>/runs/<n> --code flow3d --log <メッセージファイル>` で V0/V1。パターンが未確認の間は verdict は unknown（`check.md`）。
- 時間刻みが自動制御の場合、メッセージの dt 履歴と制限要因を見る（`check.md`「FLOW-3D の時間刻み」）。

## 段
- OpenFOAM: potentialFoam/粗格子/1 次で初期化 → 2 次定常 → mapFields → 過渡（数 FTT）→ 統計平均（fieldAverage 開始）。
- FLOW-3D 溶融池: 熱源走査の 1 本の過渡計算。冷却区間（熱源通過後〜凝固完了）まで走らせる。熱履歴を下流へ渡すなら**出力間隔を冷却速度に合わせる**（`analyze.md`）。
- 平均開始時刻を job.yaml の run 要素（`notes`）と判断ログに記録。

## 監視
- `uv run python scripts/cfd_check.py jobs/<job>/runs/<n>`（残差・Co・bounding・FLOW-3D は dt と圧力反復。実行中は V0 が「終了マーカーなし」になるので途中経過として読む）。
- OpenFOAM: 連続誤差、Courant、bounding、FPE、モニタ QoI（`cfd_steady.py`）。FLOW-3D: dt の推移・圧力反復の非収束・最高温度。異常なら `qdel` して check へ。

## extend / restart
- OpenFOAM: `startFrom latestTime`。統計平均の継続は fieldAverage の restart 設定を確認。
- Fluent: `.cas/.dat` を読み込んで継続。
- FLOW-3D: 再開データから継続（TODO: 手順）。再開後の出力間隔・履歴ファイルの連結（`simwb.py concat`）を確認。

## 記録（run 要素）
- `notes`: 実行段、平均開始時刻、Δt/CFL、restart 元、コードの version・バックエンド（CPU/GPU）。
- walltime は 1 段が収まる長さで見積もり、チェックポイント（writeInterval / FLOW-3D の再開データ出力間隔）を walltime 内に複数回入れる。
