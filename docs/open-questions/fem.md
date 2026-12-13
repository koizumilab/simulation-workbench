# 未確定事項: fem

件数: 41
コード: Abaqus, ANSYS, LS-DYNA, FEniCS, MOOSE, deal.II, その他

## setup.md

- `types/fem/setup.md:3` 前提（研究室）: コードは **MOOSE（OSS）/ CalculiX（OSS）/ Abaqus（商用）**（`overview.md` 参照）。GPU は NVIDIA のみだが FEM の標準ソルバーは CPU 並列が中心（GPU 対応は要確認）。**Abaqus はインストールしない**（ライセンス・所在・ve…
- `types/fem/setup.md:7` 1. MOOSE: 導入方法（conda 環境 / ソースビルド）、アプリ名（`<app>-opt`）、version（`<app>-opt --version`。要確認）、使う物理モジュール（`--modules` 相当のビルド対象）。
- `types/fem/setup.md:8` 2. CalculiX: ソルバー（`ccx`）の version と並列 version か（`OMP_NUM_THREADS` で スレッド並列。要確認）。
- `types/fem/setup.md:9` 3. Abaqus: ライセンスサーバ・同時利用トークン数（`abaqus licensing` 系。要確認）、version、`abaqus_v6.env`（並列設定）の所在。
- `types/fem/setup.md:12` ビルド手順（MOOSE・OSS 骨子。要確認: 公式手順は version で変わる）
- `types/fem/setup.md:13` 公式 MOOSE Getting Started（conda 配布）に従い環境を作る。アプリのビルドは `make -j` で `<app>-opt`。CalculiX はソースビルドまたは配布物（要確認）。ビルドは承認後。version・アプリ名・ビルド対象モジュールを `environment.yaml` の `c…
- `types/fem/setup.md:18` MOOSE / `mpiexec <app>-opt -i` / 標準では CPU。GPU 対応は PETSc 等の設定依存（要確認）
- `types/fem/setup.md:19` CalculiX / スレッド並列（`ccx`） / 標準では未対応（要確認）
- `types/fem/setup.md:20` Abaqus / `cpus=<N>`（トークン消費） / GPU 対応は version・ソルバー依存（要確認）。**ライセンストークンが並列数を制限**

## properties.md

- `types/fem/properties.md:28` 異方性・温度依存・ひずみ速度依存は、ソルバーが対応する構成則かを確認（対応する構成則名は要確認）。

## input.md

- `types/fem/input.md:14` `moose_static.i` / MOOSE 線形弾性（反力・最大 von Mises を CSV 出力）。ブロック名は MOOSE の version 依存（要確認）
- `types/fem/input.md:16` …qus/CalculiX へは Gmsh の `-format inp` 出力または変換器を使うが、セット名の引き継ぎは要確認。…

## run.md

- `types/fem/run.md:13` CalculiX: `ccx -i <job名>`（拡張子なし）。`OMP_NUM_THREADS`/`CCX_NPROC_EQUATIONS` で並列（要確認: version・ビルド依存）。

## check.md

- `types/fem/check.md:20` Abaqus `.sta` の列配置は Abaqus の version で異なり得る。パーサは「小数表記の連続 3 値 = 総時間・ステップ時間・増分時間」とみなす（要確認: 使用 version で 1 度目視照合）。陽解法の `.sta` は増分行を解析できない場合がある。
- `types/fem/check.md:30` PBS: Exit_status = 0。ただし Abaqus は解析失敗でも 0 を返すことがあり、**ログのマーカーを正とする**（要確認: 使用ラッパ）。
- `types/fem/check.md:44` zero pivot / numerical singularity / 拘束不足・未接続部品・材料 0 剛性（座屈・材料不安定なら numerical。要確認） / 剛体モード拘束、接続確認 / input / parameter / fix-input / ○
- `types/fem/check.md:45` MOOSE `DIVERGED_LINE_SEARCH` / `DIVERGED_MAX_IT` / `Solve Did NOT Converge` / 初期値・接線不整合・材料の非凸 / 初期値/dt 見直し、`-snes_test_jacobian` 等でヤコビアン検証（要確認: オプション名は version …
- `types/fem/check.md:48` MOOSE `*** ERROR ***`（ファイル不在以外） / 入力の誤り（実行時エラーの可能性もあり要確認） / メッセージのオブジェクト・パラメータを修正 / input / parameter（ファイル不在は missing_file） / fix-input / ○
- `types/fem/check.md:49` CalculiX `*ERROR reading ...` / その他 `*ERROR` / 入力の構文エラー / 値の誤り（後者は要確認） / 該当カードを修正 / input / syntax・parameter / fix-input / ○
- `types/fem/check.md:51` walltime 超過 / メモリ超過 / ライセンス取得失敗（Abaqus ライセンス待ち・不足を含む） / 資源・ライセンス不足（`pbs.log` と stdout の文字列。書式は要確認） / walltime・mem を調整 / ライセンス空きを確認して再投入 / resource / timeout・mem…
- `types/fem/check.md:67` **誤差推定**: ZZ（応力回復）誤差推定、Abaqus の誤差指標出力変数（名称・利用可否は version で要確認）、適応メッシュの指標。
- `types/fem/check.md:90` **陽解法の判定閾値**（`fem_balance.py energy`、値は `thresholds.json`）: `V5.etotal_drift_rel`, `V5.allae_allie_max`（文献・社内基準で 1–10% と幅がある → 要確認）, `V5.allke_allie_max`（`--qua…

## scripts/

- `types/fem/scripts/fem_check.py:44` 列配置はversion により異なり得る（要確認）ため、小数表記の連続 3 値を (total, step, inc) 時間とみなす。"""
- `types/fem/scripts/fem_check.py:156` "特異（剛体モード・未接続・剛性 0 の疑い）（要確認: 座屈・材料不安定・接触なら numerical）", ev)
- `types/fem/scripts/fem_check.py:165` return sc.Failure("input", "missing_file", "入力ファイルが開けない（要確認: メッセージ書式は version 依存）", ev)
- `types/fem/scripts/fem_check.py:167` return sc.Failure("unknown", "", "***ERROR あり。内容から入力不正か数値問題かを判断（要確認）", ev or "ログに完了マーカーなし")
- `types/fem/scripts/fem_check.py:187` "unknown", "", "'*** ERROR' または Traceback あり（要確認）", hit([p], r"\*\*\* ERROR|Traceback")))}
- `types/fem/scripts/fem_check.py:192` "unknown", "", f"終了マーカー '{marker}' なし（要確認）", f"{os.path.basename(logs[0])}: マーカーなし")}
- `types/fem/scripts/fem_check.py:240` return sc.Failure("input", "parameter", "'*** ERROR ***'（要確認: 入力の誤りか実行時エラーかはメッセージで判断）",
- `types/fem/scripts/fem_check.py:242` return sc.Failure("unknown", "", "終了マーカーなし。打切り原因を特定できない（要確認）", f"{os.path.basename(path)}: 'Finished Executing' なし")
- `types/fem/scripts/fem_check.py:264` return sc.Failure("input", "parameter", "*ERROR（要確認: 入力の誤りか数値問題かはメッセージで判断）", ev)
- `types/fem/scripts/fem_check.py:265` return sc.Failure("unknown", "", "'Job finished' なし。打切り原因を特定できない（要確認）", f"{os.path.basename(path)}: 'Job finished' なし")
- `types/fem/scripts/fem_check.py:308` failure = sc.Failure("unknown", "", f"Exit_status={es} だがログは正常終了（要確認: ラッパ・後処理）" if es not in (None, 0)
- `types/fem/scripts/fem_check.py:309` else "fail の原因を分類できない（要確認）", e0)
- `types/fem/scripts/fem_env.py:28` """dirs の直下にある `*-opt` 実行ファイル（MOOSE アプリの慣習。要確認）。"""
- `types/fem/scripts/fem_env.py:41` `ccx -v` の出力文言は未確認（要確認）。解析できなければ unknown、出力の先頭行を残す
- `types/fem/scripts/fem_guard.py:19` Abaqus 要素名で、1 次の完全積分/定ひずみ（R=低減積分, I=非適合モード, H=ハイブリッド を含まない）。要確認: 他コードは element_order/integration で判定
- `types/fem/scripts/fem_guard.py:85` "曲げ・非圧縮でロッキングの恐れ（2 次/低減/ハイブリッドを検討。要確認）")

## templates/

- `types/fem/templates/moose_static.i:1` MOOSE 線形弾性（準静的）の骨格。ブロック名は version で変わる: 旧 [Modules/TensorMechanics/Master]、新 [Physics/SolidMechanics/QuasiStatic]（使用 version で要確認）。

## thresholds.json

- `types/fem/thresholds.json:10` "source": "経験則・要調整。陽解法の ETOTAL 変動/最大エネルギー（Abaqus 解析ユーザーガイドの 1% 目安に由来。version・要件で要確認）"
- `types/fem/thresholds.json:15` "source": "経験則・要調整。ALLAE/ALLIE（アワーグラス・人工ひずみエネルギー）。文献・社内基準で 1–10% と幅がある（要確認）"
