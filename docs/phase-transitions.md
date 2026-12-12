# 種別ごとの phase 遷移の比較

共通モデルは `core/references/phases.md`。exp / job / run の分け方は `core/references/units.md`。ここでは 7 種別の共通点と相違点を整理する。

## 共通の骨格

記録（`experiments/exp_<id>/` の metadata.yaml・README.md・jobs/<job>/job.yaml）は全 phase 共通で `record-experiment` が担う。

戻り遷移は失敗の型（`core/references/failures.md`）の `failure.action` で決まる: `extend` → run（extend）、`fix-resources`/`fix-input` → input（fix）、`rerun` → run（rerun）、`redesign` → design、`report` → 人に報告。層は scheduler → resource → software → input → numerical → physical。

```
aim → system → design → input → run → check → analyze
                         ▲            ▲         ▲         │
                         │            │         └ extend ─┤ 時間/統計不足
                         │            └── fix ────────────┤ input 誤り
                         └── redesign ────────────────────┘ 解像度/系サイズ不足
```

- 環境整備 `setup-environment`（exp の外、ワークスペースに 1 つ）は phase に含めない。`simsetup.py run`（dry-run 既定）→ 承認 → `--apply`（`environment.yaml`・hook 配置）→ smoke test。`design-conditions` は `environment.yaml` の資源上限を読む。
- phase と skill: aim=`design-aim`、system=`collect-properties`・`define-system`、design=`design-conditions`、input=`prepare-inputs`・`verify-inputs`、run=`run-jobs`、check=`verify-results`、analyze=`discuss-results`（1 skill = 1 phase、`core/references/phases.md`）。system では物性値 CSV（`properties/<system>.csv`）を verified にしてから対象系を確定する。
- 全種別で check の問いは同じ: **QoI が数値パラメータに対して許容差内で収束しているか**。
- 違うのは「何に対して収束させるか」と「収束をどう測るか」。→ 検証レベル V0–V7（`core/references/verification.md`）で共通化し、手法を種別ごとに書く。
- 収束試験は「水準の比較」なので `kind: convergence` の exp として独立させ、本番の `comparison` exp が `depends_on` で参照する（全種別共通）。

### phase と skill（`core/references/phases.md`）

| phase | skill | 完了条件 | 次の phase |
|---|---|---|---|
| aim | `design-aim` | 問い・QoI・許容差・判定基準 | system |
| system | `collect-properties`, `define-system` | 物性値が verified、対象系・パラメータ出典が確定 | design |
| design | `design-conditions` | vary/fixed・job 一覧・検証レベル・仮説 | input |
| input | `prepare-inputs`, `verify-inputs` | input・`submit.sh` が揃い点検合格 | run |
| run | `run-jobs` | 全 job 終了 | check |
| check | `verify-results` | 要求検証レベルに合格 | analyze |
| analyze | `discuss-results` | 結論が出た | done |

phase に属さない skill: `route-experiment`（入口）、`record-experiment`（記録）、`setup-environment`（exp の外）。

## 相違点の一覧

| 観点 | DFT | MD | DEM | FEM | CFD | Phase Field | CA |
|---|---|---|---|---|---|---|---|
| 性質 | 決定論 | 統計 | 統計（初期充填） | 決定論 | 決定論〜統計（乱流） | 決定論〜統計（ノイズ） | 統計（核生成・方位 seed） |
| system の中心 | 汎関数・PP・構造 | 力場・組成 | 粒子形状・接触パラメータ | 形状・構成則・BC | 物性・Re・乱流モデル・BC | 自由エネルギー・界面物性・モビリティ | 界面応答関数・核生成分布・温度源 |
| design で前提となる exp | ENCUT/k 点/σ/スラブ収束 | Δt・系サイズ・長さ | パラメータ calibration・Δt・RVE | メッシュ収束 | 格子収束（GCI）・領域 | Δx・界面幅・Δt | セルサイズ・Δt（CFL）・熱側の収束 |
| input の重さ | 中（構造生成） | 大（系の構築） | 大（初期充填） | 大（メッシュ） | 大（格子・BC） | 中（パラメータ換算） | 中（温度データ変換） |
| run の多段 | relax → scf → nscf | min → NVT → NPT → prod | 生成 → 堆積 → 安定化 → 載荷 | 増分ステップ | 初期化 → 定常 → 非定常 → 平均 | 長時間連鎖（checkpoint） | 1 job = 1 実行（段なし） |
| check→run extend | まれ（緩和継続） | **頻繁**（統計） | あり（定常流） | まれ | **頻繁**（統計平均） | あり（粗大化） | まれ（restart 標準なし） |
| 主な V1 | SCF・イオン緩和 | 最小化・拘束・近接リスト | Δt/Δt_R・重なり | Newton 残差・増分 | 残差 3–4 桁 + モニタ定常 | Newton・適応 Δt | 温度データ整合・全セル凝固 |
| 主な V2 | ENCUT・k 点・σ | Δt（NVE ドリフト） | Δt・剛性スケーリング | h/p 細分化・GCI | 格子 GCI・Δt・CFL | Δx・**界面幅 W→0**・Δt | セルサイズ・Δt |
| V3 | n/a（AIMD 除く） | **中心**（平衡化・ブロック平均・seed） | seed（充填）・時間平均 | n/a | 非定常の時間平均 | ノイズ seed | seed 間・粒数 |
| 主な V4 | スーパーセル・真空・スラブ厚 | 箱サイズ（1/L） | RVE 粒子数・容器/粒径比 | 領域切断・サブモデル境界 | 上流/下流距離・ブロッケージ | 領域・2D/3D | 領域・粒数 |
| 主な V5 | 力の総和・対称性・虚振動 | 運動量・等分配・アンサンブル | KE 比・不釣合力・慣性数 | 反力釣合い・エネルギー収支 | 質量/エネルギー収支・y+ | **F 単調減少**・質量保存 | 凝固率の単調・[0,1]・tm<tl |
| setup（`types/<type>/setup.md`） | VASP は導入しない（所在・ライセンス調査のみ）、QE は骨子 | LAMMPS/GROMACS（OSS、骨子） | LAMMPS/LIGGGHTS/YADE（骨子） | MOOSE/CalculiX 骨子、Abaqus は調査のみ | FLOW-3D・Fluent は調査のみ、OpenFOAM | MICRESS は調査のみ、MOOSE 骨子 | ExaCA + Kokkos を未ビルドから build（`ca_setup.py` がスクリプト生成。ExaCA・Kokkos の version は明示指定） |
| properties（`types/<type>/properties.md`） | 参照物性・PP の出典 | 力場・参照物性 | 粒子・接触物性 | 構成則別の材料物性 | 流体・熱源・物理モデル | 自由エネルギー・界面・動力学・核生成 | 液相線/固相線・界面応答・核生成密度 |
| 主な V6 | 格子定数・形成エンタルピー | 密度・RDF・拡散係数 | 安息角・せん断・Beverloo | パッチテスト・MMS・NAFEMS | Ghia・後方ステップ・NASA TMR | PFHub・tanh・LSW | Hunt の CET・EBSD |

## 種別ごとの自動化スクリプト

`types/<type>/scripts/` → 各プラグインの `scripts/`。`*_check.py` は共通呼び出し規約（`core/references/verification.md`）に従い、verdict は `pass | fail | n/a | unknown`。core の共通スクリプト: `simwb.py`・`simenv.py`（環境調査）・`simsetup.py`（setup: `run` / `hooks` / `init-env`）・`simprops.py`（物性値 CSV の検査）・`simguard.py`・`pbs_guard.py`（hook）。`simwb.py` は `conv`（V2/V4）, `gci`（V2）, `blockavg`（V3）, `concat`（extend run の連結）。

| 種別 | V0/V1 判定 | V2 | V3 | V5 | その他 |
|---|---|---|---|---|---|
| DFT | `dft_check.py`（VASP/QE） | `dft_conv.py` → `simwb.py conv` | — | — | `dft_extract.py`（QoI 抽出）, `dft_common.py`（共有パーサ）, `dft_potcheck.py`（PP 整合）, `dft_guard.py`, `dft_env.py`（setup 調査） |
| MD | `md_check.py`（LAMMPS/GROMACS） | `md_drift.py`（NVE ドリフトで Δt） | `md_extract.py` → `md_concat.py` → `simwb.py blockavg`, `md_msd.py`（D） | `md_drift.py`, `md_ensemble.py` | `md_common.py`（共有ヘルパー）, `md_ffcheck.py`（力場の被覆）, `md_guard.py`, `md_env.py` |
| DEM | `dem_check.py`（LIGGGHTS） | `dem_timestep.py`（Δt 上限） | `dem_seeds.py`（seed 間） | `dem_check.py --ke-col/--epot-col`（KE 比）, `dem_numbers.py`（慣性数・重なり） | `dem_packing.py`（充填指標）, `dem_triaxial.py`（強度 QoI）, `dem_guard.py`, `dem_env.py` |
| FEM | `fem_check.py`（Abaqus/MOOSE/CalculiX） | `fem_mesh_h.py` → `simwb.py gci` | — | `fem_balance.py`（反力・エネルギー） | `fem_order.py`（MMS・パッチ V6）, `fem_extract.py`（QoI）, `fem_guard.py`, `fem_env.py` |
| CFD | `cfd_check.py`（OpenFOAM/Fluent）, `cfd_steady.py`（モニタ定常） | `cfd_grid.py` → `simwb.py gci` | `cfd_extract.py` → `simwb.py blockavg`, `cfd_strouhal.py` | `cfd_balance.py`（質量・エネルギー）, `cfd_mesh.py`（y+） | `cfd_yplus.py`・`cfd_turb.py`（input 見積り）, `cfd_thermal.py`（熱流体 QoI・無次元数）, `cfd_patterns.py`, `cfd_guard.py`, `cfd_env.py` |
| Phase Field | `pf_check.py`（MOOSE/MICRESS、V5 の F 単調・総組成も） | `simwb.py conv` / `gci`（Δx・W・Δt） | `simwb.py blockavg` | `pf_check.py` | `pf_fit.py`（tanh・粗大化指数 V6）, `pf_params.py`（パラメータ換算・Δt 上限）, `pf_scheil.py`, `pf_tdb.py`（TDB・.dri）, `pf_patterns.py`, `pf_guard.py`, `pf_env.py` |
| CA | `ca_check.py`（ExaCA） | `simwb.py conv`（セル・Δt） | `ca_grains.py`（seed 間）→ `simwb.py blockavg` | `ca_thermal.py check`（温度データ） | `ca_thermal.py`（G·R·Hunt・変換・CFL）, `ca_guard.py`（`memfit` を含む）, `ca_patterns.py`, `ca_env.py`, `ca_setup.py`（`simsetup.py run` の build・smoke 生成） |

## 種別ごとの遷移の特徴

- **DFT**: convergence exp → comparison exp の 2 段が最も明確。run 内の多段（relax→scf→nscf）は段ごとに V0/V1。
- **MD**: check→run（extend）のループが標準。解析は extend した run を連結した時系列に対して行う。
- **DEM**: design の前に calibration exp が入ることが多い（パラメータ同定）。キャリブレーションに使った量と検証量を分ける。
- **FEM**: V2 の GCI と V5 のエネルギー収支が中心。応力特異点は QoI にしない（aim に戻る）。
- **CFD**: V1 が「残差」と「モニタ量」の二重条件。定常で残差が下がらない場合は物理的非定常性 → design（redesign）へ戻る。
- **CA**: 熱は解かず温度場が入力。V1 は温度データの整合と全セル凝固。上流 CFD exp を `depends_on` で参照し、V3（seed）・V4（粒数）が中心。
- **Phase Field**: V2 に「界面幅」という物理と数値の中間パラメータがある。自作コードが多いため V6（MMS・解析解）を design で required に含める。

## ガードレール
各ゲート（design / input / check / analyze）で実行されるルールは `core/references/guardrails.md`、物理的妥当性の共通観点は `core/references/physical-validity.md`、種別の具体例は各 `types/<type>/check.md`。

### ガードレール件数（`types/<type>/guardrails.json`）

| 種別 | 計 | design / input / check / analyze | script / builtin / manual |
|---|---|---|---|
| dft | 29 | 5 / 8 / 8 / 8 | 18 / 6 / 5 |
| md | 26 | 6 / 9 / 10 / 1 | 10 / 4 / 12 |
| dem | 24 | 4 / 5 / 9 / 6 | 9 / 10 / 5 |
| fem | 19 | 2 / 6 / 10 / 1 | 8 / 5 / 6 |
| cfd | 29 | 1 / 5 / 15 / 8 | 8 / 12 / 9 |
| phasefield | 30 | 7 / 16 / 6 / 1 | 19 / 6 / 5 |
| ca | 25 | 4 / 8 / 6 / 7 | 13 / 4 / 8 |
| core（全種別共通、`core.` 接頭辞） | 22 | 7 / 5 / 6 / 4 | 1 / 14 / 7 |

## 判断の根拠となる共通ルール

1. check の合否は `verification.required` で事前に決め、後から緩めない。
2. 統計量は必ず SE（相関を考慮）とともに扱う。
3. 比較の有意性は「差 > 2√(u_a² + u_b²)」。
