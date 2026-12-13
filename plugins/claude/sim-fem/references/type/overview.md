# FEM の phase の特徴

- **決定論的・離散化主体**: V2（メッシュ・要素次数・時間増分）が中心。メッシュ収束は通常 convergence exp で先に確定。
- **system が「材料系 + 構成則 + 形状 + 境界条件」**: 材料データ（弾塑性・超弾性・クリープ・損傷）のフィット元を記録。境界条件の理想化が結果を支配する。
- **input = メッシュ生成**: 要素タイプ（次数・低減積分・混合定式化）の選択が V1/V2 に直結（ロッキング・アワーグラス）。
- **非線形は増分–反復**: V1 = Newton–Raphson の残差収束と増分制御。陽解法はエネルギー収支（V5）が中心。
- **V&V の枠組みが確立**: コード検証（MMS・パッチテスト）と解の検証（GCI）を区別する（ASME V&V 10）。

- **code と version**: MOOSE / CalculiX / Abaqus の version・構成（MOOSE のアプリ・モジュール）・並列設定・資源上限は `environment.yaml`（`setup-environment`、`setup.md`）が正本で `system.code.version` に写す。構成則の実装・入力キー名・ログ文言は version 依存、並列数・解法で丸め差が出る。結果の比較は version が同じ exp 内でのみ（`plan.md`「code の version・並列」）。
- **スクリプト**: `scripts/fem_*.py`（`fem_check` V0/V1、`fem_balance` V5、`fem_mesh_h` V2、`fem_order` V6、`fem_extract` analyze）。雛形は `templates/type/`。詳細は check.md 冒頭の表。

| phase | FEM で特に注意すること |
|---|---|
| aim | QoI: 最大応力・変位・反力・固有振動数・座屈荷重・温度・破壊荷重。応力特異点を QoI にしない |
| system | 形状（CAD の version）、構成則とパラメータ出典（物性は `properties.md`・CSV の `property_refs`、理想化は `assumptions`）、接触・摩擦、境界条件の理想化 |
| design | `design.hypothesis`、メッシュ収束の depends_on、陰/陽解法、静的/動的、対称性の利用 |
| input | メッシュ品質、要素タイプ、単位系、境界条件・荷重の適用面 |
| run | 増分制御、リスタート、メモリ（直接法ソルバ） |
| check | 残差収束、メッシュ収束（GCI）、エネルギー収支、反力釣合い、パッチテスト/MMS、ベンチマーク |
| analyze | 応力の評価位置（積分点/節点平均）、特異点の扱い、パス抽出 |
