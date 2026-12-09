# FEM: plan（P1–P3）

## system のキー
```yaml
system:
  description: ""
  geometry: {source: "", version: "", symmetry: null, units: "mm-N-s-MPa"}
  materials:
    - name: ""
      model: linear_elastic       # elastoplastic(J2,硬化則)/hyperelastic(Neo-Hookean, Ogden)/viscoelastic/creep/damage
      params: {}
      source: ""                  # 試験データ・文献・フィット手順
  contact: {pairs: [], friction: null, formulation: ""}
  boundary_conditions: []         # 拘束・荷重・温度・初期条件（理想化の根拠）
  analysis: {type: static, solver: implicit, nonlinear_geometry: false}
  code: {name: Abaqus, version: ""}
  sources: []
```

## 典型的な exp
| kind | vary | QoI | 判定 |
|---|---|---|---|
| convergence | 要素サイズ h（比 r ≥ 1.3、3 水準以上） | QoI | GCI_fine < tolerance、観測次数が理論次数付近 |
| convergence | 要素次数（p）・要素タイプ | QoI | 差 < tolerance |
| convergence | 時間増分・質量スケーリング（陽解法） | QoI・運動エネルギー比 | 差 < tolerance |
| calibration | 構成則パラメータ | 荷重–変位 vs 試験 | 試験のばらつき内 |
| comparison | 形状・材料・荷重条件 | QoI | 差 > U |

- 追加 kind 例: `verification`（パッチテスト・MMS・解析解ベンチマークによるコード検証。V6 のみ必須、`fem_order.py`）、`convergence` の線形ソルバ許容差感度（V1）、領域サイズ掃引（V4）。
- 水準設計: 最粗でも荷重経路が表現できる粗さから r ≥ 1.3（推奨 2）で 3〜4 水準。細分化は一様、またはメッシュ生成パラメータ（`mesh_conv.geo` の `h`）1 つで制御し、水準ごとに N と h を記録する。
- メッシュ収束 exp は本番比較 exp より先に実施し、本番は `design.depends_on` で参照する。収束の確認は代表ケース（最も厳しい荷重・形状）で行う。

## verification.required の推奨
- 全 exp: V0, V1, V5
- convergence: + V2
- 新しい要素/材料ルーチン（UMAT 等）: + V6（パッチテスト・解析解・MMS）
- 動的（陽解法）: + V5 のエネルギー収支を必須化
- 確率的入力（ばらつき材料・モンテカルロ）: + V3
- 無限領域・サブモデル・対称切断: + V4
- 実験と比較する exp: + V6（実験の不確かさ併記）

## QoI 設計と許容差の目安
| QoI | 収束の速さ | tolerance の考え方 |
|---|---|---|
| 変位・反力・ひずみエネルギー | 速い | 例 0.5–1%（要件次第） |
| 点応力・最大応力 | 遅い | 例 2–5%、特異点なら QoI を変更 |
| 固有振動数 | 速い（低次） | 低次 0.5–1%、高次は緩める |
| 座屈荷重・破壊荷重 | 中 | 初期不整・非線形に依存。感度も別 exp |
- 数値は例であり、aim.decision（何を決めるか）から逆算して設定する。

## 設計上の注意
- 応力特異点（鋭い角・点荷重・点拘束）では応力はメッシュ収束しない → QoI を応力集中部から離れた量・積分量・平均量にするか、実形状の R を入れる。
- 対称性を使う場合、荷重・変形モード（座屈・振動）が対称と限らない点を確認。
- 接触・塑性・座屈を含む問題は荷重増分の刻みも V2 の対象（増分半減で QoI 不変）。
- 陽解法の質量スケーリング・荷重速度の加速は準静的性（運動エネルギー/内部エネルギー < 5%）で制約。
