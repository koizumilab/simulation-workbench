# CA（セルオートマトン凝固組織）の phase の特徴

**基準 version: ExaCA 2.1.0**（LLNL/ExaCA の GitHub Releases で最新の tag、2025-10-22 公開。確認日 2026-12-12）。入力キー・単位・温度ファイル形式・出力は 2.1.0 の `examples/`・`examples/README.md`・`src/` で確認したものを断定し、出典を併記する。使う version は未決定で、決まれば変わり得る（変わったら該当箇所を再確認）。実際に使う version は `environment.yaml`（`code`）と `system.code.version` に記録し、結果の比較は version が同じ exp 内でのみ行う。

- **反復ソルバが無い**: 格子上の局所規則（界面応答関数に従うセル捕捉・核生成）を時間発展させる。V1 は「残差」ではなく**入力の整合（温度データの範囲・補間）と全セル凝固**で定義する（`check.md`）。
- **温度場は入力**: ExaCA は熱を解かない。温度場の入力元は (a) **解析的温度場**（一定の G・R の一方向凝固、スポット溶融。2.1.0 の解析型は Directional・Spot・SingleGrain のみ）、(b) **外部熱解析の温度履歴**（FLOW-3D 等の CFD exp → 点ごとの融解時刻・液相線通過時刻・冷却速度）。(b) は CA の exp が CFD の exp を `design.depends_on` で参照し、受け渡しの注意事項は `references/lib/thermal-coupling.md`。
- **確率的**: 核生成（位置・過冷度）と結晶方位の乱数 → seed 間のばらつき（V3）、粒数が少ないと統計不足（V4）。
- **QoI は組織の統計量**: 粒径・アスペクト比・柱状晶/等軸晶・集合組織。ばらつきを伴うので解析は統計（粒数・SE）が前提。
- **物理は有効モデル**: 界面応答関数（V(ΔT) の多項式）と核生成分布（密度・平均過冷度・標準偏差）は合金ごとの有効パラメータ。固相変態・再結晶・液相流動は含まない。
- **GPU/MPI**: Kokkos によるバックエンド選択（ビルド時に決まる）。バックエンド・version・資源上限は `environment.yaml` と `setup.md` から取る（ここに値を書かない）。並列数・バックエンドで乱数列が変わり、結果は統計的にしか一致しない（V7）。GPU は NVIDIA のみ（型番混在）で、デバイスメモリが領域上限を決める。

| phase | CA で特に注意すること |
|---|---|
| aim（design-aim） | QoI: 平均粒径/粒面積・アスペクト比・柱状晶/等軸晶分率・CET 位置・集合組織指標・EBSD との一致 |
| system（collect-properties, define-system） | 合金・界面応答関数（出典）・核生成分布・基板（粒径・方位）・温度源（解析的/外部）・問題タイプ。物性は `properties.md` が語彙 |
| design（design-conditions） | hypothesis（`design.hypothesis`）・セルサイズ・時間刻み・領域・seed 数・熱側の収束・上流 exp の `depends_on` |
| input（prepare-inputs, verify-inputs） | JSON 入力、材料・方位ファイル、温度データ変換（`ca_thermal.py`）、`thermal_transfer.json` |
| run（run-jobs） | 実行環境は `environment.yaml`、MPI/GPU、restart は標準では無い前提（要確認）→ walltime 見積り |
| check（verify-results） | 正常終了・出力完全性、温度データ範囲・全セル凝固、セル/Δt 収束、seed 間、領域・粒数、凝固率、EBSD・Hunt 比較、CPU/GPU 差（`scripts/ca_check.py` 等） |
| analyze（discuss-results） | 粒径分布・アスペクト比・CET・極点図/IPF・EBSD 比較、不確かさ |

## ガードレール・スクリプト・雛形
- `guardrails.json`（`ca.thermal.*`）、`references/lib/thermal-coupling.md`（熱履歴 → 組織の注意事項の正本）。
- `scripts/`: `ca_check.py`（V0/V1）, `ca_thermal.py`（G·R·CET、温度履歴 → ExaCA 形式、範囲チェック、CFL）, `ca_grains.py`（粒統計）, `ca_guard.py`（ガード判定）, `ca_common.py`, `ca_patterns.py`。
- `templates/type/`: `exaca_input.jsonc`, `thermal_transfer.json`, `temperature_checklist.md`。
- **ExaCA の JSON キー名・ファイル名・ログ文言・単位は version 依存**（2.1.0 でも旧キーが deprecated 扱いのものがある）。確認できていないものは「要確認」とし、公式（LLNL/ExaCA の `examples/`・`examples/README.md`・`src/`）で埋める。推測で埋めない。
