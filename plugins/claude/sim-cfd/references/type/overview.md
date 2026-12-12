# CFD の phase の特徴

- **3 つの収束を区別**: 反復収束（残差・モニタ量, V1）、格子・時間刻み収束（GCI, V2）、統計収束（非定常乱流の時間平均, V3）。
- **熱流体（伝熱・相変化・溶融池）では収支が主役**: エネルギー収支（入熱 = 吸熱 + 放熱 + 蓄熱 + 潜熱, V5）、温度場の格子収束（V2）、物性（固相線/液相線/潜熱）の出典（V6 の前提）。
- **input = 格子 + 境界条件 + 物理モデル選択**: 壁面 y+ と壁処理の整合、温度場の第 1 セル、熱源モデル、格子品質が結果を支配。
- **run は多段**: 定常（または粗格子）で初期化 → 非定常へ切替 → 過渡を捨てる → 統計平均。FLOW-3D の溶融池は非定常 1 本（熱源走査）が基本。
- **check → run の extend**: 統計サンプル不足・未定常・walltime 切れは再開で解決。
- **下流連携**: FLOW-3D の熱履歴は CA 法（ExaCA, sim-ca）等の入力になる。出力間隔・全履歴・単位の記録が run/analyze の要点（`analyze.md`）。
- **V&V の手順が標準化**: Celik et al. (2008) の GCI、ASME V&V 20。

| phase | CFD で特に注意すること |
|---|---|
| aim（design-aim） | QoI: 抗力/揚力係数、圧力損失、Nu、流量、速度プロファイル、再付着長、St。熱流体: 最高温度、溶融池寸法、液相率、凝固時間、冷却速度・G・R |
| system（collect-properties / define-system） | 流体物性（温度依存と出典。`properties.md`、`system.property_refs`）、Re/Ma/Pr/Pe/Ra/Ste/Marangoni、乱流モデル、多相・相変化・熱源の有無、使用コードと version（`system.code.version`、結果の比較は version が同じ exp 内のみ） |
| design（design-conditions） | 格子収束の depends_on、定常/非定常、平均化時間（FTT）、hypothesis（`design.hypothesis`）。job は params 差分のみ |
| input | 格子品質、y+、温度場の第 1 セル、境界条件、スキーム、物理モデル選択、初期条件 |
| run | CFL・拡散数・dt 制御、定常→非定常、サンプリング開始、出力間隔（熱履歴を渡す場合） |
| check | 残差 + モニタ定常、質量/エネルギー収支、GCI、Δt 感度、統計収束、領域感度、ベンチマーク |
| analyze | 時間平均・スペクトル・無次元化・壁面量の積分、熱履歴 → 冷却速度・G・R・液相線通過時刻 |

## 自動化の対応（プラグインの `scripts/`）
| phase / V | スクリプト |
|---|---|
| input | `cfd_yplus.py`, `cfd_turb.py`, `cfd_grid.py`, `cfd_mesh.py`（checkMesh）, `cfd_thermal.py numbers`（無次元数・Fo） |
| run/check V0–V1 | `cfd_check.py`（OpenFOAM / Fluent / FLOW-3D）, `cfd_steady.py` |
| check V2 | `cfd_grid.py` → `simwb.py gci` |
| check V3 | `cfd_extract.py` → `simwb.py blockavg`, `cfd_strouhal.py` |
| check V5 | `cfd_balance.py --kind mass|energy`, `cfd_mesh.py`（yPlus） |
| analyze 熱 | `cfd_thermal.py history`（液相線/固相線通過・冷却速度・G・R・ExaCA 行） |
| ゲート | `guardrails.json` の規則 → `cfd_guard.py`（熱履歴の出力間隔・全履歴・メタ、拡散数、V2 記録） |
| 未自動化 | LES 解像度、領域感度の比較表、ベンチマーク比較（V6）、運動量収支、FLOW-3D の収支項目の抽出（要確認） |
共通ヘルパーは `cfd_common.py`（時系列表の読み込み・ログ走査）、FLOW-3D ログパターンは `cfd_patterns.py`。CSV 連結・ブロック平均・GCI は core の `simwb.py`。
