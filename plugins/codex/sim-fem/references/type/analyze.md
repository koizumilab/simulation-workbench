# FEM: analyze（P7）

## QoI 抽出
- Abaqus: `abaqus python` + odbAccess で場・履歴出力をスクリプト抽出。MOOSE: Postprocessor/VectorPostprocessor の CSV、Exodus は meshio/ParaView(pvpython)。
- 抽出位置（節点/積分点/要素平均/節点平均）を明記。節点平均は不連続部（材料境界）で不正確。

- 抽出は QoI 定義書（何を・どこで・どの出力変数で）を README に残し、全 job で同一のスクリプトを使う。`uv run python scripts/fem_extract.py <csv> --col ... --stat ... --x/--y ... --stiffness F --peak`（初期剛性・ピーク荷重）。
- 応力: 積分点値を基本とし、節点外挿・平均値は不連続部で使わない。パス/断面は線形化（膜+曲げ）や平均で評価。
- 水準間比較の表は `--append-csv` で作り `simwb.py conv|gci` に渡す。

## 典型的な QoI
| QoI | 注意 |
|---|---|
| 最大 von Mises 応力 | 特異点・境界条件起因の集中を除外。パス上・体積平均も併記 |
| 変位・剛性 | 収束が速い。GCI で不確かさ |
| 反力・荷重–変位 | ピーク荷重、初期剛性 |
| 固有振動数 | モード形状の一致を確認して比較（MAC） |
| 座屈荷重 | 線形固有値 vs 非線形（初期不整）の差 |
| 応力拡大係数 J 積分 | 積分経路依存性がないこと |

## 比較・判定
- 比較の差 Δ と合成不確かさ 2u_num（`core` の共通式）を比べて有意性を判定。メッシュ収束 exp の GCI は u_disc として `depends_on` から引用。
- 荷重–変位曲線は図（数値表も `analysis/` に保存）。実験比較は同じ位置・同じ量で、実験の不確かさを併記。
- 結果の応力が降伏・許容値と比較される場合、評価規格（安全率・評価位置）を記録。

## 不確かさ
- u_disc: GCI_fine（depends_on）。
- 材料パラメータ・境界条件の不確かさは入力不確かさとして別記（感度解析・モンテカルロは別 exp）。
