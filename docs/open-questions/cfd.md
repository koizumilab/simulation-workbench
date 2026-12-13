# 未確定事項: cfd

件数: 53
コード: FLOW-3D, OpenFOAM, ANSYS Fluent, その他有限体積/LBM コード

## setup.md

- `types/cfd/setup.md:3` …rsion の調査と smoke test のみ）。ソルバー実行ファイル・ライセンスサーバ・GPU ソルバーの有無は**要確認**。…
- `types/cfd/setup.md:9` 3. Fluent: ライセンス（`ANSYSLMD_LICENSE_FILE`）、version、`fluent -g` でのバッチ起動の可否（要確認）。
- `types/cfd/setup.md:13` ビルド済み module があればそれを使う。無ければ公式 install 手順（ESI/Foundation のいずれかに固定。要確認）に従い承認後にビルド。version・MPI を `environment.yaml` の `code.build` に記録。商用コードは対象外。
- `types/cfd/setup.md:18` FLOW-3D / solver の MPI/OpenMP ビルド（要確認） / GPU ソルバー（有無・対応モデルは要確認。対応しない物理モデルあり得る）
- `types/cfd/setup.md:20` Fluent / `-t<N>` / GPU ソルバーは version 依存（要確認）

## properties.md

- `types/cfd/properties.md:21` vapor_pressure_coefficients / 要確認 / 蒸発・反跳圧モデル（`physics.evaporation`） / T 依存 / 文献 / 任意
- `types/cfd/properties.md:30` 液相線/固相線は平衡か非平衡（Scheil）か、組成範囲を記録。Flow-3D 側の相変化の定義（固相率の扱い）との整合は要確認。
- `types/cfd/properties.md:32` 粉末床の場合の有効熱伝導率・有効密度の扱いは要確認。

## overview.md

- `types/cfd/overview.md:31` 未自動化 / LES 解像度、領域感度の比較表、ベンチマーク比較（V6）、運動量収支、FLOW-3D の収支項目の抽出（要確認）

## plan.md

- `types/cfd/plan.md:37` **GPU 有無**: FLOW-3D の GPU ソルバーと CPU ソルバーは対応する物理モデル・数値手法が異なり得る（要確認）。バックエンドが異なる job を同じ exp で比較しない。バックエンドを変えたら V7 で QoI の一致を確認。

## input.md

- `types/cfd/input.md:24` 雛形の `<...>` を埋める。OpenFOAM の functionObject 構文は version（ESI/Foundation）で異なる（要確認）。

## run.md

- `types/cfd/run.md:3` コマンド・module・バックエンド・資源の上限は `environment.yaml` と `setup.md` から取る（ここに値を埋め込まない）。GPU の有無で FLOW-3D の solver 起動・対応物理モデルが変わり得る（要確認）ため、同じ exp 内ではバックエンドを統一する。
- `types/cfd/run.md:18` 段 / 内容 / 要確認（TODO）

## check.md

- `types/cfd/check.md:6` `cfd_check.py` の FLOW-3D は `--code flow3d --log <メッセージファイル> [--pattern KEY=REGEX]`。パターンの既定は `cfd_patterns.py`（**全て要確認・未設定の項目は unknown**）。ログ文言・ファイル名は FLOW-3D の v…
- `types/cfd/check.md:13` FLOW-3D: **要確認**。V0 は (1) 正常終了マーカー（`complete` パターン）、(2) 致命エラー（`fatal`）、(3) NaN/Inf（`nan`）。`complete` が未設定なら V0 は `unknown`（pass にしない）。TODO: 実ログで正常終了時に出る行・異常終了時の…
- `types/cfd/check.md:14` Fluent: `Error:`, `Divergence detected in AMG solver: <変数>`, `floating point exception`。終了マーカーは version・journal 依存のため V0 は「エラーなし＋要求反復/時刻到達」で判断（要確認）。
- `types/cfd/check.md:26` **FLOW-3D の時間刻み（V1。パターンは要確認）**: メッセージファイルの 1 ステップ行（`step_line`: 名前付きグループ cycle/time/dt）から dt の履歴を取り、`dt_last/dt_max < V1.dt_collapse_ratio` を numerical/instabil…
- `types/cfd/check.md:42` **LES の解像度**: 解像乱流エネルギー比 > 80%（Pope）、壁面解像 LES は Δx+≈50–100, Δz+≈15–40, y+<1（文献により幅がある目安。要確認）、SGS 粘性比 ν_sgs/ν。LES の「格子収束」は SGS モデルと格子が一体なので RANS の GCI と意味が異なる（解像…
- `types/cfd/check.md:102` 移流 `Co = UΔt/Δx`、熱源通過時間 `D_beam/V_scan` に対して Δt が十分小さい（目安: 通過時間の数十分の 1 以下。経験則・要確認）。
- `types/cfd/check.md:129` …lease、FLOW-3D の solver version）。GPU ソルバーと CPU ソルバーの差は結果に出得る（要確認）。…

## analyze.md

- `types/cfd/analyze.md:7` FLOW-3D: 結果ファイル（flsgrf 系の想定・要確認）は専用ポストプロセッサ/変換ツールで時系列 CSV・断面・体積積分に書き出す（TODO: 手順と書き出せる量）。書き出した CSV を `cfd_extract.py`（列確認）へ。
- `types/cfd/analyze.md:38` **ExaCA 形式**: `--exaca-out` は 1 行 `x,y,z,tm,tl,cr`（融解時刻・液相線時刻・冷却速度）を追記する。**列の並び・単位・必須の形式は ExaCA の version で確認（要確認）**。大量の点は FLOW-3D 側のポスト処理で一括出力して同形式に変換する（スクリプト化…

## scripts/

- `types/cfd/scripts/cfd_check.py:3` 対応: OpenFOAM（log.*）, ANSYS Fluent（transcript の residual 表）, FLOW-3D（パターンは cfd_patterns.py。全て要確認）。
- `types/cfd/scripts/cfd_check.py:40` (r"FOAM FATAL IO ERROR", "input", "syntax", "辞書の入出力エラー（キー欠落・構文。要確認）"),
- `types/cfd/scripts/cfd_check.py:41` (r"FOAM FATAL ERROR", "software", "other", "OpenFOAM の致命エラー（原因は文面で要確認）"),
- `types/cfd/scripts/cfd_check.py:45` (r"(?i:floating point exception)", "numerical", "divergence", "FPE（発散の疑い。要確認）"),
- `types/cfd/scripts/cfd_check.py:46` (r"(?i:licen[cs]e)", "resource", "license", "ライセンスエラー（要確認）"),
- `types/cfd/scripts/cfd_check.py:47` (r"(?i:cannot (open|read)|no such file|not found)", "input", "missing_file", "ファイルが開けない（要確認）"),
- `types/cfd/scripts/cfd_check.py:48` (r"^\s*Error:", "software", "other", "Fluent の Error:（要確認）"),
- `types/cfd/scripts/cfd_check.py:53` (r"(?i)floating point exception", "numerical", "divergence", "FPE（要確認）"),
- `types/cfd/scripts/cfd_check.py:54` (r".", "software", "other", "FLOW-3D 側の致命エラー（パターンは要確認。メッセージ全文で原因を再分類）"),
- `types/cfd/scripts/cfd_check.py:216` ev.append("非定常: 時間ステップ内反復の低下は固定の閾値で判定しない。各ステップ末の残差を目視で確認（要確認）")
- `types/cfd/scripts/cfd_check.py:272` ev.append("閾値: " + th.fmt("V1.dt_collapse_ratio", "V1.pressure_nonconv_frac") + "（パターンは要確認）")
- `types/cfd/scripts/cfd_check.py:338` v0_unk.append(f"{name}: FLOW-3D の正常終了マーカー未設定（--pattern complete=... で指定。要確認）")
- `types/cfd/scripts/cfd_check.py:343` v0_fails.append(sc.Failure("unknown", "", "終了マーカーなし（途中終了/walltime 切れの疑い。要確認）", f"{name}: 末尾に終了マーカーなし"))
- `types/cfd/scripts/cfd_check.py:359` v0_fails.append(sc.Failure("unknown", "", "終了マーカー 'End' なし（途中終了。要確認）", f"{name}: 'End' なし"))
- `types/cfd/scripts/cfd_env.py:46` "note": "FLOW-3D の version・GPU ソルバー有無・ライセンスサーバは手で確認（要確認）。OpenFOAM は WM_PROJECT_VERSION（ESI/Foundation で意味が違う）",
- `types/cfd/scripts/cfd_patterns.py:4` FLOW-3D: **全て要確認**（version・設定でファイル名・メッセージ文言が異なる）。実ファイルで確認して埋める。
- `types/cfd/scripts/cfd_patterns.py:9` log_globs          run_dir 内の既定ログ名（glob）。要確認（TODO: 実際のメッセージ/サマリーファイル名）
- `types/cfd/scripts/cfd_patterns.py:22` "log_globs": ["hd3msg*"],          # TODO 要確認
- `types/cfd/scripts/cfd_patterns.py:23` "complete": [],                     # TODO 要確認: 正常終了時に出る行
- `types/cfd/scripts/cfd_patterns.py:25` r"MPI_ABORT was invoked"],  # 汎用。FLOW-3D 固有の文言は TODO 要確認
- `types/cfd/scripts/cfd_patterns.py:27` "step_line": "",                    # TODO 要確認
- `types/cfd/scripts/cfd_patterns.py:28` "pressure_nonconv": [],             # TODO 要確認
- `types/cfd/scripts/cfd_patterns.py:29` "dt_limit": {},                     # TODO 要確認
- `types/cfd/scripts/cfd_steady.py:54` f"{a.col} が末尾窓で定常でない（振動・ドリフト。物理的非定常の可能性もあり要確認）", ev)
- `types/cfd/scripts/cfd_thermal.py:8` [--xyz X Y Z --exaca-out f.csv] # ExaCA 入力形式の 1 行を追記（列・単位は要確認: x,y,z,tm,tl,cr）

## templates/

- `types/cfd/templates/flow3d/prepin_record.md:6` 区分 / 項目 / 値 / prepin のキー名（要確認） / 単位 / [vary]
- `types/cfd/templates/fluent/run.jou:2` ; TUI コマンドは Fluent のバージョンで異なる場合がある（要確認）。
- `types/cfd/templates/openfoam/system/controlDict:3` functionObject の構文は OpenFOAM のバージョン（ESI/Foundation）で差がある。使用 version のチュートリアルと照合（要確認）。
- `types/cfd/templates/openfoam/system/controlDict:65` timeStart       <T_AVG_START>;   // ESI の指定。Foundation での指定方法は要確認

## thresholds.json

- `types/cfd/thresholds.json:16` "source": "Fluent の energy 既定の収束基準 1e-6（要確認）に準拠した経験則。熱流体は流れより厳しく取る"
- `types/cfd/thresholds.json:41` "source": "経験則・要調整（FLOW-3D の圧力反復非収束メッセージ行数/ステップ数。パターン要確認）"
