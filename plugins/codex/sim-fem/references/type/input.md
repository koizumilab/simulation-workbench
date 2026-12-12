# FEM: input

## 構成
- Abaqus: `.inp`（*Node/*Element/*Material/*Step/*Boundary/*Output）。CalculiX 同形式。
- FEniCS/MOOSE/deal.II: 弱形式/入力ファイル（`.i`）+ メッシュ（Gmsh `.msh`, Exodus `.e`）。
- メッシュ生成スクリプト（Gmsh `.geo`/Python API）を exp に残し、h をパラメータ化して収束試験に再利用。

## 雛形（プラグインの `templates/type/`）
| ファイル | 用途 |
|---|---|
| `mesh_conv.geo` | Gmsh: 穴あき板 1/4 モデル。`-setnumber h <値>` でメッシュ水準を掃引（`hr` で穴周り細分化比）。物理グループ名が境界条件名になる |
| `abaqus_static.inp` / `abaqus_explicit.inp` | Abaqus 陰解法（静的）/ 陽解法（準静的）の骨格。エネルギー・反力出力要求を含む |
| `calculix_static.inp` | CalculiX 静的解析の骨格 |
| `moose_static.i` | MOOSE 線形弾性（反力・最大 von Mises を CSV 出力）。ブロック名は MOOSE の version 依存（要確認） |

- メッシュ生成例: `gmsh templates/type/mesh_conv.geo -2 -setnumber h 1.0 -order 2 -format msh2 -o mesh_h1.0.msh`（`msh2` 形式は MOOSE の FileMeshGenerator・meshio 等で広く読める。使用ソフトの対応形式を確認）。Abaqus/CalculiX へは Gmsh の `-format inp` 出力または変換器を使うが、セット名の引き継ぎは要確認。
- メッシュ収束の job 群: メッシュファイル名と `h`/要素数を job.yaml `params` に記録し、`uv run python scripts/fem_mesh_h.py` で h を算出。

## job の差分
- **job には `params` の差分（h・要素次数・時間増分・質量スケーリング・荷重など）だけを持たせ**、input は生成する（job ごとに input 全体をコピー・手編集しない）。
- 複数 exp で使う資源（材料試験データ・共通メッシュ等）はパスとハッシュで参照する（コピーしない）。
- 雛形（`templates/type/`）はコード別（Abaqus 静的/陽解法・CalculiX・MOOSE）に 1 つずつ。変える箇所は雛形内のコメントを参照し、似た雛形を増やさない。

- ガードが前提とする記録（詳細は `check.md`「FEM の規約」）: `design.fixed.h_converged`、`system.geometry.units`、`system.materials[].source`、job `params` の `h` / `element_type` / `element_order` / `integration`。

## 点検表（dry-check）
| 項目 | 確認 |
|---|---|
| 単位系 | 一貫系（mm–N–s–MPa–t/mm³ 等）。密度の単位ミスは動的解析で致命的 |
| メッシュ品質 | アスペクト比、ヤコビアン（> 0.3–0.6）、歪み角、最小内角。負ヤコビアン 0 |
| 要素タイプ | 曲げに 1 次完全積分（せん断ロッキング）× / 非圧縮に変位定式化（体積ロッキング）× → 2 次 or 低減積分 or ハイブリッド。低減積分はアワーグラス制御 |
| 剛体モード | 静的解析で拘束不足がないか（6 自由度） |
| 境界条件 | 適用面・方向・座標系（局所座標）、過拘束による応力集中 |
| 荷重 | 合計荷重 = 意図した値（反力で確認予定） |
| 接触 | マスター/スレーブ、初期貫入・隙間、摩擦係数 |
| 材料 | 全要素に割り当て、塑性データが単調、超弾性の安定性チェック（Drucker） |
| ステップ | 初期/最小/最大増分、非線形幾何（NLGEOM）、時間 |
| 出力 | QoI の出力要求（場/履歴）、反力、エネルギー（ALLIE/ALLKE/ALLAE/ALLWK 等） |
| job 間差分 | vary 以外の差なし（メッシュ収束ではメッシュ以外を同一に） |
| 試験 | データチェック（Abaqus `datacheck`）、線形 1 増分 |
| 材料データ | 塑性: 真応力–真塑性ひずみ（公称値の誤入力に注意）。超弾性: 試験モード（単軸・二軸・せん断）の網羅 |
| 出力頻度 | 履歴出力の間隔が荷重ピーク・接触開閉を捉える（V5 のエネルギー CSV 用に ALLIE/ALLKE/ALLAE/ALLWK/ETOTAL を履歴出力） |
| 荷重の与え方 | 集中荷重は特異点 → 分布荷重/変位制御。陽解法は smooth step 振幅 |
| メッシュ収束 job | 要素タイプ・積分・ソルバ許容・ステップ・出力定義を全水準で同一。メッシュ水準のみ変える |
| 重複節点・未接続 | 結合部品の節点一致/tie 定義、重複要素なし |
