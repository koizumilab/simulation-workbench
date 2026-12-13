# FEM: plan（aim / system / design）

skill は該当節を読む: `design-aim` → aim、`collect-properties`・`define-system` → system、`design-conditions` → design。

## aim（design-aim）
- QoI は特異点を避けて選ぶ。許容差は `aim.decision`（何を決めるか）から逆算する。
- 本番 comparison はメッシュ収束 convergence exp を `design.depends_on` で参照する（下「design」の典型的な exp）。

### QoI 設計と許容差の目安
| QoI | 収束の速さ | tolerance の考え方 |
|---|---|---|
| 変位・反力・ひずみエネルギー | 速い | 例 0.5–1%（要件次第） |
| 点応力・最大応力 | 遅い | 例 2–5%、特異点なら QoI を変更 |
| 固有振動数 | 速い（低次） | 低次 0.5–1%、高次は緩める |
| 座屈荷重・破壊荷重 | 中 | 初期不整・非線形に依存。感度も別 exp |
- 数値は例であり、aim.decision（何を決めるか）から逆算して設定する。

## system（collect-properties / define-system）
必要な物性は `properties.md`（`schema.json` の `property_names`）。CSV（`<workspace>/properties/<system>.csv`）の verified 行を `system.property_refs`（{パラメータ: 行 id}）で参照し、CSV に無い採用値（理想化した境界条件・硬化則の外挿など）は `system.assumptions`（{パラメータ: 理由}）に理由を書く。応力–ひずみ出典が公称か真かを note に残す。

### system のキー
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
  code: {name: Abaqus, version: ""}   # name・version 必須（未確認は "unknown"）。version は environment.yaml の code.version と一致させる
  properties_required: true  # 物性値が不要な exp（収束試験など）は false + properties_waiver_reason（理由）。design-aim で確認
  properties_file: ""        # 物性値 CSV（<workspace>/properties/<system>.csv）
  property_refs: {}          # {パラメータ: CSV の行 id}
  assumptions: {}            # {パラメータ: 理由}
  sources: []
```

### code の version・並列（version 依存）
- バックエンド・実行ファイル・version・資源上限は `environment.yaml`（`setup-environment`、`setup.md`）が正本。値を埋め込まず `system.code.version`（MOOSE はアプリ名・ビルドモジュールも）へ写す。**結果の比較は version が同じ exp 内でのみ行う**。
- version で変わり得る箇所（version を併記して記録）: 構成則の実装・既定値（Abaqus の材料モデル・要素定式化、MOOSE の Material/Kernel 名と入力ブロック名、CalculiX の要素・材料カード）、接触定式化の既定、非線形収束判定・自動増分の既定、ログ/出力ファイル名（`.sta`/`.msg` の列配置など）。ユーザーサブルーチン（UMAT 等）は version とハッシュを記録。
- 並列数・スレッド数・解法（直接法/反復法）で丸め差が出る。比較する exp 内では並列設定と線形ソルバ許容差を固定する。GPU は標準ソルバーでは主に使わない（`environment.yaml` に GPU が無ければ `design.pbs` に `ngpus` を入れない）。Abaqus はライセンストークンが並列数・同時 job 数を制限。

## design（design-conditions）

### 典型的な exp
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

### hypothesis の立て方
`design.hypothesis` に「vary が QoI をどう動かすか」と根拠（理論収束次数・先行 exp）を書く。例:
- 「要素サイズ h を 1/2 ずつ 3 水準に細かくすると最大変位は理論次数 2 で収束し、GCI_fine < 1%。応力集中部の点応力は収束しない」
- 「質量スケーリング係数を上げると運動エネルギー比が増え、5% を超える水準で反力がずれる」

### verification.required の推奨
- 全 exp: V0, V1, V5
- convergence: + V2
- 新しい要素/材料ルーチン（UMAT 等）: + V6（パッチテスト・解析解・MMS）
- 動的（陽解法）: + V5 のエネルギー収支を必須化
- 確率的入力（ばらつき材料・モンテカルロ）: + V3
- 無限領域・サブモデル・対称切断: + V4
- 実験と比較する exp: + V6（実験の不確かさ併記）

### 設計上の注意
- 応力特異点（鋭い角・点荷重・点拘束）では応力はメッシュ収束しない → QoI を応力集中部から離れた量・積分量・平均量にするか、実形状の R を入れる。
- 対称性を使う場合、荷重・変形モード（座屈・振動）が対称と限らない点を確認。
- 接触・塑性・座屈を含む問題は荷重増分の刻みも V2 の対象（増分半減で QoI 不変）。
- 陽解法の質量スケーリング・荷重速度の加速は準静的性（運動エネルギー/内部エネルギー < 5%）で制約。

### job 構成・資源見積もり
- 水準ごとに job を分ける（メッシュ水準・増分・次数）。vary 以外は fixed。直接法はメモリ（自由度）が律速、陽解法は増分数が時間を決める。walltime・メモリ・並列数の上限は `environment.yaml` と smoke test の実測から取る。
