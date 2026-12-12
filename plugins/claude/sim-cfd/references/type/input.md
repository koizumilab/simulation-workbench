# CFD: input

job は params の差分だけ（`plan.md`「DRY」）。

## 構成
- **OpenFOAM**: `system/`（controlDict, fvSchemes, fvSolution, blockMeshDict/snappyHexMeshDict, decomposeParDict）、`constant/`（物性・乱流・polyMesh）、`0/`。
- **Fluent**: case/journal（バッチ用 TUI）。
- **FLOW-3D**: prepin ファイル 1 本（格子・形状・物理・数値・出力を含む）が input の中心（下節）。
- 格子/形状の生成スクリプト（blockMesh のパラメータ化、snappy、Gmsh、STL）を残す。

## 雛形・補助スクリプト
| 目的 | 場所（プラグインルート基準） |
|---|---|
| OpenFOAM controlDict / fvSchemes / fvSolution | `templates/type/openfoam/system/` |
| Fluent journal | `templates/type/fluent/run.jou` |
| FLOW-3D の prepin 記録（主要パラメータ索引。基準 1 つ + `[vary]` 列） | `templates/type/flow3d/prepin_record.md` |
| 熱流体の設定チェックリスト | `templates/type/flow3d/thermal_checklist.md` |
| 熱履歴の受け渡しメタ | `templates/type/thermal/meta.yaml` |
| 第 1 セル高さ・境界層層数 | `uv run python scripts/cfd_yplus.py --U <U> --L <L> --nu <nu> --yplus 1` |
| 入口 k, ε, ω と Re | `uv run python scripts/cfd_turb.py --U <U> --I 0.05 --l <l> --nu <nu> --L <L>` |
| 無次元数・δ_T 目安・拡散数 | `uv run python scripts/cfd_thermal.py numbers --rho --cp --k --mu --U --L --beta --dT --dsigma_dT --Lf --dx --dt` |
| 格子水準の h と r | `uv run python scripts/cfd_grid.py --cells N1 N2 N3 --dim 3` |
| checkMesh の判定 | `checkMesh > log.checkMesh; uv run python scripts/cfd_mesh.py log.checkMesh` |
- 雛形の `<...>` を埋める。OpenFOAM の functionObject 構文は version（ESI/Foundation）で異なる（要確認）。

## FLOW-3D の input（**全項目で実ファイル・version のマニュアルと照合する。以下は構成の整理であり、キー名・構文は書かない**）
| 区分 | 決めること | 備考 / 実ファイルで確認（TODO） |
|---|---|---|
| prepin | 入力ファイルの名前・編集手段（GUI で作って prepin を保存 / 手編集 / 生成スクリプト） | TODO: ファイル名の規約。生成スクリプトで作る |
| メッシュブロック | ブロック数・範囲・セルサイズ・ブロック間の格子比 | 熱源・溶融池域を細かく。セルの縦横比を大きくしない（TODO: 推奨値は version のマニュアル） |
| FAVOR | 形状（STL 等）の取り込みと格子への当てはめ（セル内の開口率・体積率で表す方式） | 形状はセルサイズに対して解像されているか FAVOR 表示で確認 |
| 自由表面 | VOF / TruVOF による界面追跡の有無 | 溶融池・キーホールで必須 |
| 物理モデル | 熱伝達（エネルギー方程式）、共役伝熱（固体）、凝固/融解、表面張力と Marangoni、蒸発・反跳圧、放射、重力・浮力、粘性/乱流 | 各モデルの有効化の手順・入力項目は TODO |
| 熱源 | レーザー/入熱の分布・出力・ビーム半径・吸収率・走査経路 | 入力方式（組込モデルか入熱 user 関数か）は TODO。吸収率は system で出典 |
| 物性 | 流体物性（温度依存表）、固相線・液相線・潜熱 | `system.property_refs` の CSV 行から。CSV（`system.properties_file`）は下流の組織計算と同一 |
| 境界条件 | 各面（壁・対称・圧力・流出入・温度/熱流束） | |
| 初期条件 | 初期温度・流体領域・速度 | |
| 数値設定 | 時間刻みの初期/最小/最大、自動制御の有無、圧力反復の許容値・最大反復数、移流スキーム、陽的/陰的の選択 | TODO: 項目名と既定値。熱的な刻み制約は `check.md` |
| 出力 | 終了時刻、結果ファイル・履歴（プローブ）・再開データの出力間隔 | 熱履歴を下流へ渡すなら出力間隔を細かく（`analyze.md`） |
- 設定した値は `templates/type/flow3d/prepin_record.md` の形で記録（実ファイルのハッシュ付き）。

## 点検表（dry-check）
| 項目 | 確認 |
|---|---|
| 格子品質 | OpenFOAM: `checkMesh`（`V2.mesh_nonorth_max`, `V2.mesh_skewness_max`、`Mesh OK`、負体積 0）。FLOW-3D: ブロックの縦横比・隣接比・FAVOR の確認（TODO: 診断の出方） |
| y+ / 壁処理 | 低 Re 型 y+≈1、壁関数 30–300（`V5.yplus_*`）。事前推定は `cfd_yplus.py`、実行後 `yPlus` で確認 |
| 熱境界層 | 温度場の第 1 セル・壁近傍層数が δ_T（`cfd_thermal.py numbers`）に対して十分 |
| 境界層 | 層数 ≥ 10–15（低 Re）、成長率 ≤ 1.2 |
| 境界条件 | 入口（速度/流量・乱流量）、出口（圧力・逆流）、壁（no-slip・粗さ・温度/熱流束）、対称・周期の整合 |
| 物性・無次元数 | 設定値から Re/Ma/Pr/Pe/Ra/Ste を再計算して aim と一致 |
| 熱源 | 出力・吸収率・半径・走査速度・経路が aim と一致。入熱 ηP をログで確認する計画 |
| スキーム | 対流項 2 次。1 次風上は初期化のみ（FLOW-3D は選択肢と既定を TODO で確認） |
| ソルバ | 圧力–速度連成、緩和係数、許容値、最大反復数 |
| 時間 | Δt・CFL・拡散数（陽的な場合）・熱源通過時間（ビーム径/走査速度）に対する刻み |
| モニタ | QoI（力係数・流量・最高温度・溶融池体積）、プローブ、収支用の境界フラックス |
| 並列分割 | 分割数 = mpiprocs / ncpus |
| job 間差分 | vary 以外の差なし |
| 領域 | 上流/下流/側方距離、基板の厚さ・幅（熱が基板で閉じ込められないか） |
| 初期条件 | 発散しやすい場合は 1 次/粗格子/小さい Δt で初期化 |
| 閉領域 | 圧力基準（OpenFOAM `pRefCell`）。FLOW-3D は TODO |
| version・環境 | `system.code.version`（version 依存の入力キー・既定は version を併記）、精度、バックエンド（CPU/GPU ソルバー）、ライセンスを job.yaml/README に記録（V7）。値は `environment.yaml` から |
