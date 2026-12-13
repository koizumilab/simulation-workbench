# CFD: analyze

解釈では `design.hypothesis`（vary が QoI をどう動かすか）と結果を照合し、外れた場合は原因（物性・モデル・格子）を discuss-results の結論に書く。結果の比較は `system.code.version` が同じ exp 内のみ。

## QoI 抽出
- OpenFOAM: functionObjects（forces/forceCoeffs, surfaceFieldValue, probes, sampling）の出力 `postProcessing/`。ParaView(pvpython)、PyFoam、fluidfoam。Fluent: report definitions の出力ファイル。
- FLOW-3D: 結果ファイル（flsgrf 系の想定・要確認）は専用ポストプロセッサ/変換ツールで時系列 CSV・断面・体積積分に書き出す（TODO: 手順と書き出せる量）。書き出した CSV を `cfd_extract.py`（列確認）へ。
- 非定常: 平均区間を check で決めた t0 以降に限定。
- 時系列の CSV 化: `uv run python scripts/cfd_extract.py <postProcessing の .dat> --col Cd --tmin <t0> -o analysis/<name>.csv`。平均と SE は `simwb.py blockavg`、St は `scripts/cfd_strouhal.py`。
- 収束した水準の値は metadata `verification.exp_level.V2` の GCI から外挿値と `GCI_fine` を引用。

## 典型的な QoI
| QoI | 注意 |
|---|---|
| Cd, Cl, Cp | 参照面積・速度・密度を明記 |
| 圧力損失 | 断面平均の取り方（面積平均/質量流量平均） |
| Nu, 熱伝達率 | 基準温度の定義 |
| 最高温度・溶融池寸法 | 溶融の判定（液相率>0 / T>液相線）と寸法の測り方（深さ・幅・長さ、断面位置）を明記 |
| 冷却速度・G・R | 局所量。位置・液相線通過の定義・単位。`cfd_thermal.py history`（下記） |
| St 数 | FFT/Welch、周波数分解能 Δf=1/T（`cfd_strouhal.py`）。St = fL/U の L, U の定義を明記 |
| 速度/RMS プロファイル | 実験と同じ位置・無次元化 |
| 再付着長 | 壁面せん断応力の符号変化、格子収束が遅い |

## 不確かさ
- u_disc: GCI_fine（格子）+ Δt 感度。
- u_stat: 平均の SE（V3）。
- u_iter: 反復収束の残余変動（通常小）。
- 入力不確かさ（入口条件・物性）は別記。

## 比較・報告
- 差 Δ が `2 u_num`（`core/references/verification.md` の合成）を超えて初めて有意。u_disc は GCI_fine、u_stat は blockavg の SE。
- 参照量（ρ, U_ref, L_ref, A_ref, 基準温度）と平均区間・平均方法を表に明記。無次元化後に他研究と比較。
- 図: 収束曲線（GCI）、時系列と平均区間、プロファイルは実験/DNS と同位置・同無次元化。

## 組織計算への熱履歴の受け渡し（FLOW-3D → ExaCA / MICRESS 等。詳細は `references/lib/thermal-coupling.md`）
- **計算**: `uv run python scripts/cfd_thermal.py history runs/<n>/thermal/<probe>.csv --col T --liquidus <T_L> --solidus <T_S> [--xyz X Y Z --exaca-out f.csv]`。出力: ピーク温度、融解時刻 `t_melt`（昇温での液相線通過）、降温の液相線通過 `t_liq`・固相線通過 `t_sol`、冷却速度（`cr_liq`: 液相線位置の区間勾配、`cr_mean`: 液相線→固相線の平均、K/s）。
- **G・R**: 冷却速度 = G·R。2 点（凝固方向に距離 d）の履歴から `R = d/Δt_liq`, `G = (T₂(t_liq1) − T_L)/d`（`--col2 --dist`）、または R（走査速度×cosθ など）か G を与えて他方を出す（`--R` / `--G`）。G/R・G×R も出力（凝固組織マップの軸）。点ごとの値は局所量で格子依存が大きい。
- **ExaCA 形式**: `--exaca-out` は 1 行 `x,y,z,tm,tl,cr`（融解時刻・液相線時刻・冷却速度）を追記する。**列の並び・単位・必須の形式は ExaCA の version で確認（要確認）**。大量の点は FLOW-3D 側のポスト処理で一括出力して同形式に変換する（スクリプト化は未着手）。
- **出力設定（送り手）**:
  - 出力間隔: 冷却速度から液相線→固相線の通過時間を見積もり、その区間に ≥ `V5.thermal_output_samples_min` 点入る間隔にする（ガードレール `cfd.thermal.output_interval`）。
  - 範囲の切り出し: 組織計算の領域（凝固した溶融池底・パス間など）に必要な点・時間だけを出力。
  - **全履歴**: 溶融前から凝固完了まで。多パス/多層は再溶融を含む全履歴（`cfd.thermal.full_history`）。
  - 記録: 座標系・時間原点・単位・物性参照を `runs/<n>/thermal/meta.yaml`（`templates/type/thermal/meta.yaml`）に（`cfd.thermal.handoff_meta`）。
  - 液相線・固相線・潜熱は**下流と同じ物性データ**（パス+ハッシュ）で定義。
  - 熱解析の格子・Δt 収束が下流の組織指標（粒径・集合組織）に効く。温度場の収束だけでなく冷却速度・G/R の収束も確認。
- **成果物の扱い**: `thermal/` を exp の成果物として出所（exp/job/run、ハッシュ）を README に記録し、下流 exp は `depends_on` で参照する。
