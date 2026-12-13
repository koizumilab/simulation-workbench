# Phase Field の phase の特徴

- **モデルパラメータが物性から導出される**: 界面エネルギー・界面幅・モビリティ・自由エネルギー（CALPHAD 等）から勾配係数・障壁高さ・カイネティック係数を計算する。この写像（system）が検証の起点。
- **界面幅という人工的な長さ**: 数値解像度（格子 Δx）だけでなく「界面幅 → 0（鋭い界面極限）」への収束も問う（V2 と V4 の中間）。薄界面極限（Karma–Rappel）・反溶質トラッピング補正の有無。
- **研究室の主力は MICRESS**（多相場・Steinbach 系の商用コード。凝固・析出・相変態の組織予測）。MOOSE/PRISMS-PF/自作は解析解・ベンチマーク・コード検証で併用。MICRESS 固有の記述は各 md の「MICRESS」節。
- **自作コードが多い**: コード検証（解析解・MMS・エネルギー散逸）の比重が大きい。
- **勾配流の性質**: Allen–Cahn/Cahn–Hilliard は自由エネルギーが単調減少（V5 の強力な指標）。CH は保存量（質量）を保存。
- **確率的要素**: 核生成ノイズ・初期揺らぎ → seed 平均（V3）。

| phase | Phase Field で特に注意すること |
|---|---|
| aim（design-aim） | QoI: 成長速度・先端半径・組織サイズ（λ, SDAS）・粗大化速度・相分率・析出物サイズ分布 |
| system（collect-properties / define-system） | 自由エネルギー（CALPHAD DB/放物近似）、界面エネルギー・異方性、拡散係数・モビリティ、界面幅の選択（`properties.md`、`system.property_refs`）。コードの version（`system.code.version`、結果の比較は version が同じ exp 内のみ） |
| design（design-conditions） | Δx・界面幅・Δt・領域サイズ・次元（2D/3D）の根拠、ノイズ・seed、hypothesis（`design.hypothesis`） |
| input | パラメータの換算（物理単位 ↔ 無次元。`scripts/pf_params.py`）、初期条件（核・揺らぎ）、雛形 `templates/type/` |
| run | 長時間（粗大化）→ restart 前提、適応格子 |
| check | 界面内格子点数、安定条件、エネルギー単調減少、質量保存、解析解再現、界面幅依存、格子異方性（`scripts/pf_check.py`, `pf_fit.py`） |
| analyze | 界面抽出（φ=0.5 等値面）、組織の統計、スケーリング則（局所指数） |

## MICRESS の特徴（要確認項目は各 md 節）
- **多相場（Steinbach 系）**: 相ごとの φ_i（Σφ_i=1）と成分場。界面幅は**格子点数で指定**（数値界面幅）。物理界面幅は表現せず、薄界面補正（反溶質トラッピング等）の有無・適用条件がモデル側の設定。
- **熱力学データ連携**: 線形化状態図（ml, k 等）か Thermo-Calc TQ インターフェース経由の CALPHAD DB。線形化は**有効範囲外で誤差が出る**ため範囲の確認が検証項目（V1/V5）。
- **入力は driving file（.dri）**: 節ごとのキーワード形式。実行はバッチ（ライセンス必須、PBS 投入）。再開は restart ファイル。時間刻みは自動制御が基本（履歴が検証対象）。
- 指標の中心: 相分率 vs Scheil/てこ、アーム間隔（一次・二次）、偏析、凝固温度範囲。2D/3D 差・領域サイズ・核生成パラメータ感度が主な不確かさ源。
- **共有資源**: 基準 .dri・線形化データ等は job の params の差分で作る。複数 exp で使う DB はパス+ハッシュで参照。
