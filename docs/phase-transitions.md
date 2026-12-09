# 種別ごとの phase 遷移の比較

共通モデルは `core/references/phases.md`。exp / job / run の分け方は `core/references/units.md`。ここでは 7 種別の共通点と相違点を整理する。

## 共通の骨格

記録（`experiments/exp_<id>/` の metadata.yaml・README.md・jobs/<job>/job.yaml）は全 phase 共通で `record-experiment` が担う。

戻り遷移は失敗の型（`core/references/failures.md`）の `failure.action` で決まる: `extend` → run（extend）、`fix-resources`/`fix-input` → input（fix）、`rerun` → run（rerun）、`redesign` → design、`report` → 人に報告。層は scheduler → resource → software → input → numerical → physical。

```
P1 aim → P2 system → P3 design → P4 input → P5 run → P6 check → P7 analyze
                         ▲            ▲         ▲         │
                         │            │         └ extend ─┤ 時間/統計不足
                         │            └── fix ────────────┤ input 誤り
                         └── redesign ────────────────────┘ 解像度/系サイズ不足
```

- 全種別で P6 の問いは同じ: **QoI が数値パラメータに対して許容差内で収束しているか**。
- 違うのは「何に対して収束させるか」と「収束をどう測るか」。→ 検証レベル V0–V7（`core/references/verification.md`）で共通化し、手法を種別ごとに書く。
- 収束試験は「水準の比較」なので `kind: convergence` の exp として独立させ、本番の `comparison` exp が `depends_on` で参照する（全種別共通）。

## 相違点の一覧

| 観点 | DFT | MD | DEM | FEM | CFD | Phase Field | CA |
|---|---|---|---|---|---|---|---|
| 性質 | 決定論 | 統計 | 統計（初期充填） | 決定論 | 決定論〜統計（乱流） | 決定論〜統計（ノイズ） | 統計（核生成・方位 seed） |
| P2 の中心 | 汎関数・PP・構造 | 力場・組成 | 粒子形状・接触パラメータ | 形状・構成則・BC | 物性・Re・乱流モデル・BC | 自由エネルギー・界面物性・モビリティ | 界面応答関数・核生成分布・温度源 |
| P3 で前提となる exp | ENCUT/k 点/σ/スラブ収束 | Δt・系サイズ・長さ | パラメータ calibration・Δt・RVE | メッシュ収束 | 格子収束（GCI）・領域 | Δx・界面幅・Δt | セルサイズ・Δt（CFL）・熱側の収束 |
| P4 の重さ | 中（構造生成） | 大（系の構築） | 大（初期充填） | 大（メッシュ） | 大（格子・BC） | 中（パラメータ換算） | 中（温度データ変換） |
| P5 の多段 | relax → scf → nscf | min → NVT → NPT → prod | 生成 → 堆積 → 安定化 → 載荷 | 増分ステップ | 初期化 → 定常 → 非定常 → 平均 | 長時間連鎖（checkpoint） | 1 job = 1 実行（段なし） |
| check→run extend | まれ（緩和継続） | **頻繁**（統計） | あり（定常流） | まれ | **頻繁**（統計平均） | あり（粗大化） | まれ（restart 標準なし） |
| 主な V1 | SCF・イオン緩和 | 最小化・拘束・近接リスト | Δt/Δt_R・重なり | Newton 残差・増分 | 残差 3–4 桁 + モニタ定常 | Newton・適応 Δt | 温度データ整合・全セル凝固 |
| 主な V2 | ENCUT・k 点・σ | Δt（NVE ドリフト） | Δt・剛性スケーリング | h/p 細分化・GCI | 格子 GCI・Δt・CFL | Δx・**界面幅 W→0**・Δt | セルサイズ・Δt |
| V3 | n/a（AIMD 除く） | **中心**（平衡化・ブロック平均・seed） | seed（充填）・時間平均 | n/a | 非定常の時間平均 | ノイズ seed | seed 間・粒数 |
| 主な V4 | スーパーセル・真空・スラブ厚 | 箱サイズ（1/L） | RVE 粒子数・容器/粒径比 | 領域切断・サブモデル境界 | 上流/下流距離・ブロッケージ | 領域・2D/3D | 領域・粒数 |
| 主な V5 | 力の総和・対称性・虚振動 | 運動量・等分配・アンサンブル | KE 比・不釣合力・慣性数 | 反力釣合い・エネルギー収支 | 質量/エネルギー収支・y+ | **F 単調減少**・質量保存 | 凝固率の単調・[0,1]・tm<tl |
| 主な V6 | 格子定数・形成エンタルピー | 密度・RDF・拡散係数 | 安息角・せん断・Beverloo | パッチテスト・MMS・NAFEMS | Ghia・後方ステップ・NASA TMR | PFHub・tanh・LSW | Hunt の CET・EBSD |

## 種別ごとの自動化スクリプト

`types/<type>/scripts/` → 各プラグインの `scripts/`。`*_check.py` は共通呼び出し規約（`core/references/verification.md`）に従い、verdict は `pass | fail | n/a | unknown`。共通の `simwb.py` は `conv`（V2/V4）, `gci`（V2）, `blockavg`（V3）, `concat`（extend run の連結）。

| 種別 | V0/V1 判定 | V2 | V3 | V5 | その他 |
|---|---|---|---|---|---|
| DFT | `dft_check.py`（VASP/QE） | `dft_conv.py` → `simwb.py conv` | — | — | `dft_extract.py`（QoI 抽出）, `dft_common.py`（共有パーサ） |
| MD | `md_check.py`（LAMMPS/GROMACS） | `md_drift.py`（NVE ドリフトで Δt） | `md_extract.py` → `md_concat.py` → `simwb.py blockavg`, `md_msd.py`（D） | `md_drift.py`, `md_ensemble.py` | `md_common.py`（共有ヘルパー） |
| DEM | `dem_check.py`（LIGGGHTS） | `dem_timestep.py`（Δt 上限） | `dem_seeds.py`（seed 間） | `dem_check.py --ke-col/--epot-col`（KE 比）, `dem_numbers.py`（慣性数・重なり） | `dem_packing.py`（充填指標）, `dem_triaxial.py`（強度 QoI） |
| FEM | `fem_check.py`（Abaqus/MOOSE/CalculiX） | `fem_mesh_h.py` → `simwb.py gci` | — | `fem_balance.py`（反力・エネルギー） | `fem_order.py`（MMS・パッチ V6）, `fem_extract.py`（QoI） |
| CFD | `cfd_check.py`（OpenFOAM/Fluent）, `cfd_steady.py`（モニタ定常） | `cfd_grid.py` → `simwb.py gci` | `cfd_extract.py` → `simwb.py blockavg`, `cfd_strouhal.py` | `cfd_balance.py`（質量・エネルギー）, `cfd_mesh.py`（y+） | `cfd_yplus.py`・`cfd_turb.py`（P4 見積り） |
| Phase Field | `pf_check.py`（MOOSE/MICRESS、V5 の F 単調・総組成も） | `simwb.py conv` / `gci`（Δx・W・Δt） | `simwb.py blockavg` | `pf_check.py` | `pf_fit.py`（tanh・粗大化指数 V6）, `pf_params.py`（パラメータ換算・Δt 上限） |
| CA | `ca_check.py`（ExaCA） | `simwb.py conv`（セル・Δt） | `ca_grains.py`（seed 間）→ `simwb.py blockavg` | `ca_thermal.py check`（温度データ） | `ca_thermal.py`（G·R·Hunt・変換・CFL）, `ca_guard.py` |

## 種別ごとの遷移の特徴

- **DFT**: convergence exp → comparison exp の 2 段が最も明確。P5 内の多段（relax→scf→nscf）は段ごとに V0/V1。
- **MD**: P6→P5（extend）のループが標準。解析は extend した run を連結した時系列に対して行う。
- **DEM**: P3 の前に calibration exp が入ることが多い（パラメータ同定）。キャリブレーションに使った量と検証量を分ける。
- **FEM**: V2 の GCI と V5 のエネルギー収支が中心。応力特異点は QoI にしない（P1 に戻る）。
- **CFD**: V1 が「残差」と「モニタ量」の二重条件。定常で残差が下がらない場合は物理的非定常性 → P3（redesign）へ戻る。
- **CA**: 熱は解かず温度場が入力。V1 は温度データの整合と全セル凝固。上流 CFD exp を `depends_on` で参照し、V3（seed）・V4（粒数）が中心。
- **Phase Field**: V2 に「界面幅」という物理と数値の中間パラメータがある。自作コードが多いため V6（MMS・解析解）を P3 で required に含める。

## ガードレール
各ゲート（design / input / check / analyze）で実行されるルールは `core/references/guardrails.md`、物理的妥当性の共通観点は `core/references/physical-validity.md`、種別の具体例は各 `types/<type>/check.md`。

### ガードレール件数（`types/<type>/guardrails.json`）

| 種別 | 計 | design / input / check / analyze | script / builtin / manual |
|---|---|---|---|
| dft | 28 | 4 / 8 / 8 / 8 | 18 / 6 / 4 |
| md | 25 | 5 / 9 / 10 / 1 | 10 / 4 / 11 |
| dem | 24 | 4 / 5 / 9 / 6 | 9 / 10 / 5 |
| fem | 19 | 2 / 6 / 10 / 1 | 8 / 5 / 6 |
| cfd | 29 | 1 / 5 / 15 / 8 | 8 / 12 / 9 |
| phasefield | 30 | 7 / 16 / 6 / 1 | 19 / 6 / 5 |
| ca | 24 | 4 / 7 / 6 / 7 | 12 / 4 / 8 |

## 判断の根拠となる共通ルール

1. P6 の合否は `verification.required` で事前に決め、後から緩めない。
2. 統計量は必ず SE（相関を考慮）とともに扱う。
3. 比較の有意性は「差 > 2√(u_a² + u_b²)」。
