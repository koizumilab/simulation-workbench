# CA: check— 検証手法

スクリプト（プラグインルート基準）: `scripts/ca_check.py`（V0/V1）, `scripts/ca_thermal.py`（温度データ・CFL・Hunt）, `scripts/ca_grains.py`（V2/V3/V4 の QoI、`--check` で閾値判定）, `scripts/ca_guard.py`（ガードレール）。V2–V4 の水準比較は `scripts/simwb.py conv|gci|blockavg`。閾値は `thresholds.json` のキー。ガードレールは `guardrails.json`（`ca.thermal.*`）、熱履歴の注意事項は `references/lib/thermal-coupling.md`。

## 自動判定の入口
```bash
uv run python scripts/ca_check.py runs/1 [--log log.exaca] [--patterns ca_patterns.json] \
  [--temperature tmtlcr.csv --dt-out S --freezing-range K] [--grains grains.csv --layout grid2d]
```
- 判定できないレベルは `unknown`。ログ文言は ExaCA 2.1.0 で確認した値（run.md「標準出力・ログの文言」。**version 依存**。`system.code.version` が違うなら再確認）。出力ファイル名は入力の `OutputFile` で決まるため `--patterns` の `outputs` で設定する（ExaCA は出力を開けたか確認しない）。

## V0 正常終了・出力完全性
| 確認 | 根拠 |
|---|---|
| 正常終了 | `Exit_status = 0`（PBS）、終了マーカー `Total time = `（stdout、2.1.0 CAtimers.hpp。`ca_patterns.py` の既定） |
| クラッシュ | segfault、`MPI_ABORT`、Kokkos/C++ 例外（`ca_patterns.py` の rules） |
| 入力不備 | `what(): Error: …`（2.1.0 の入力検証。既定 rule で input/parameter）、ファイルが開けない・JSON パースエラー（文言は要確認）→ input。`MPI_Abort` は使われず他 rank が止まり得る → timeout でもログ先頭の `Error:` を見る |
| 出力 | 実行ログ `<OutputFile>.json`・VTK が存在し空でない（`outputs`。名前は run.md） |
| 資源 | walltime（restart 記載なしのため `fix-resources`）、メモリ/GPU メモリ（ガード `ca.gpu.memory_fit`。GPU メモリ不足の文言は要確認） |

## V1 入力整合・全セル凝固（反復収束の代わり）
CA は反復ソルバを持たない。V1 は次で定義する。
- **温度データ**: 有限・`tm < tl`・`cr > 0`、領域を覆う、出力間隔×冷却速度/凝固温度範囲 ≤ `V1.sampling_ratio_max`、液相線を上回ったまま終わる点 ≤ `V1.unfinished_fraction_max`、無効点 ≤ `V1.temp_invalid_fraction_max`（`ca_thermal.py check|convert`、`ca_check.py --temperature`）。
- **時間刻み**: V·dt/Δx ≤ `V1.cfl_max`（`ca_thermal.py cfl`）。
- **全セル凝固**: 終了時に未凝固セルが残らない（`V1.unsolidified_fraction_max`。未凝固 ID の値は要確認、`--unsolidified-id`）。
- 補間・出力間隔・再溶融の扱いは `references/lib/thermal-coupling.md` §1, §3（ガード `ca.thermal.output_interval`, `liquidus_crossing`, `remelt_policy`）。

## V2 セルサイズ・時間刻み収束
- セルサイズ水準（Δx_1 > Δx_2 > …、比 ≥ 1.3）で QoI（平均粒径[`mean_grain_diameter`]・アスペクト比・集合組織指標）を `ca_grains.py` で計算し `simwb.py conv`、3 水準で `simwb.py gci`（h = Δx。粒の離散化が支配的で次数は不規則になり得る → 漸近域の仮定を確認）。
- セルあたりの粒径（`V2.min_cells_per_diameter`、`ca_grains.py --check`）。
- 時間刻み: dt を半減して QoI 差 < tolerance。Δx と dt は同時に動かさない（別系列）。
- external の場合: 熱解析の格子・出力間隔の変更に対する CET 位置・粒径の変化（`references/lib/thermal-coupling.md` §7）。
- 核生成密度を「セルあたり確率」で渡す実装では Δx で実効核数が変わる。体積密度で一定になっているか確認。

## V3 統計収束（seed）
- 乱数（核生成位置・過冷度・方位）の seed を変えた n ≥ `V3.seeds_min`（推奨 5）。`ca_grains.py f1 f2 ... --check` が平均径の平均 ± 95% 区間と `V3.rel_se_max` を判定。粒数・等軸晶率・集合組織指標も同様に。
- seed は job.yaml に記録。同一 seed の再実行で一致するか（V7）。

## V4 領域・粒数
- 領域サイズを変えて QoI が変わらない。粒数 ≥ `V4.grains_min`（`ca_grains.py --check`）。境界に接する粒を除いた統計（`--drop-border`）と含めた統計の差。
- 周期/自由境界の影響、基板の厚み、柱状晶の高さ方向の成長余裕（CET の位置が領域端にない）。
- 熱履歴の切り出し範囲・境界近傍（`references/lib/thermal-coupling.md` §6）。

## V5 物理整合
| 項目 | 手法 |
|---|---|
| 凝固率 | 温度データで溶融するセル数（tm/tl のある点）と、粒 ID が書き換わったセルの数が一致（`V5.solidified_fraction_mismatch_max`。判定は手動/補助スクリプト） |
| 温度場との整合 | 溶融域寸法・ピーク温度分布が熱解析と一致（`ca.thermal.melt_pool_match`）、凝固の向き（柱状晶が熱流方向に沿う）、G・R の算出位置（`references/lib/thermal-coupling.md` §4） |
| 凝固完了 | V1 の全セル凝固（終了時刻・未凝固の残り） |
| 熱の整合 | 液相線・固相線・潜熱が熱解析と同一データ（`ca.thermal.same_material_data`）、過冷の二重計上なし（`undercooling_not_doubled`） |
| 再溶融 | 再溶融域で前の粒が消え、基板方位を引き継ぐ（エピタキシー）こと（方針は `ca.thermal.remelt_policy`） |
| 対象外の明記 | 固相変態・再結晶・液相流動を含まない（`solid_state_scope`, `flow_effect`） |

### V5/V6 の物理的妥当性ガードレール（`ca.phys.*`）
`cr>0`・`tm<tl`・G,R≥0・凝固率の単調増加と [0,1]・全セル凝固（builtin `phys.*` または `ca_thermal.py check` / `ca_guard.py solidified`）、粒径・アスペクト比の下限（`ca_grains.py --csv` の出力に `phys.range`）、CET と Hunt の整合（`ca_guard.py cet`、入力 JSON は `{params:{n0,dtn,dtc|a,n}, points:[{G,R,observed}]}`）、方位分布の偏り（`orientation`）、エピタキシャル継承（`epitaxy`）。許容差は `V5.monotone_tol` `V5.epitaxy_fraction_min` `V6.cet_mismatch_frac_max` `V6.orientation_max_class_fraction`。

## V6 検証（validation）
- **解析モデル**: Hunt の CET（G·R·N0·ΔTn から G_c）を `ca_thermal.py rates` で計算し、CA の CET 位置（G, R の掃引）と比較。柱状先端過冷度 ΔTc=(aV)^(1/n) の a, n（KGT 等へのフィット）は合金ごとに文献で要確認。係数（0.617、φ 依存）は Hunt 1984 / Gäumann 2001 で要確認。KGT/Lipton–Glicksman–Kurz の界面応答関数と CA の V(ΔT) の整合。
- **実験**: EBSD（粒径分布・アスペクト比・極点図/IPF）、溶融池断面、デンドライト間隔。同じ断面・同じ面積・同じ最小粒径で比較（EBSD の最小粒径・面積重み/個数重みを揃える）。核生成パラメータのキャリブレーション用データと検証用データを分ける（`V6.grain_size_rel_err` は目安。`aim.qoi.tolerance` を優先）。
- **ベンチマーク**: ExaCA 公式の例題（`examples/`、2.1.0 に `Inp_DirSolidification.json` 等）で正常終了・出力形式を確認（smoke test）。論文結果との定量比較は要確認。

## V7 再現性
- 同じ入力・同じ seed の再実行で一致（同一バックエンド・並列数）。
- バックエンド（CPU/GPU）・MPI ランク数を変えると乱数列が変わり得る → 結果が V3 の SE 内（`V7.qoi_rel_diff_max`）で一致するか。ビット一致は要求しない（要確認）。
- バックエンド・arch・version を `environment.yaml` の `code.build`（backend, kokkos_arch）・`code.version` と**一致**させて記録（CPU/GPU 比較は別 build 同士なので、各 job の実行ログ JSON の `ExaCAVersion`・`ExaCACommitHash`・`KokkosVersion`・`NumberMPIRanks` と `environment.yaml`・`system.code.version`/`system.backend`/`kokkos_arch` が一致することを確認）。不一致は比較不可（別 version・別 arch の混在）。
- version（git hash）・Kokkos バックエンド・入力・材料/方位/温度ファイルの sha256 を記録。

## 失敗パターン
| 症状 | 原因 | category / subcategory | action |
|---|---|---|---|
| ログが途中で切れ Exit 271 | walltime 超過 | resource / timeout | fix-resources（restart 不可前提。`--restartable` で extend） |
| `bad_alloc`・GPU メモリ確保エラー（文言は要確認） | 領域/セル数がメモリ超過（`ca.gpu.memory_fit` で事前判定） | resource / memory（または software / other） | fix-resources（領域・ランク数） |
| ファイルが開けない | 材料・方位・温度ファイルのパス | input / missing_file | fix-input |
| `what(): Error: …` / JSON パース・キーのエラー | キー名・型の誤り・非推奨キー（version 差。2.1.0: `MeanSize`→`MeanBaseplateGrainSize`、`PowderDensity`→`MeanPowderGrainSize`） | input / syntax / parameter | fix-input |
| segfault・MPI_ABORT | 入力の範囲外（温度データの座標が領域外など）・バグ | software / crash・mpi_abort | report（先に最初に落ちた rank のログ） |
| 未凝固セルが残る | 温度データが領域を覆わない・終了時刻不足 | input / parameter | fix-input |
| 温度データに tm>=tl・cr<=0 | 変換ミス・サイクル選択・出力間隔 | input / parameter | fix-input |
| 粒が全て巨大/微小 | 核生成密度の単位誤り（桁） | input / parameter | fix-input |
| 柱状晶が溶融池に沿わない | 座標の向き・時間原点の取り違え | input / parameter | fix-input（`references/lib/thermal-coupling.md` §6） |
| QoI が seed で大きく変わる | 粒数不足・領域が小さい | physical / nonphysical（V3/V4 fail） | redesign（領域↑・seed↑） |
| セルを半分にすると粒径が大きく変わる | セル解像度不足・核生成の離散化 | physical / nonphysical（V2 fail） | redesign（セル↓） |
| 結果が CPU/GPU で系統的に違う | バグ・乱数以外の差 | physical / nonphysical（V7） | report |
| 不明 | — | unknown | report |

## 参考（文献・要確認含む）
- Hunt, Mater. Sci. Eng. 65, 75 (1984); Gäumann et al., Acta Mater. 49, 1051 (2001)（CET 判定）
- Kurz–Giovanola–Trivedi (KGT), Acta Metall. 34, 823 (1986)
- ExaCA 公式リポジトリ LLNL/ExaCA（タグ 2.1.0: README.md, examples/README.md, bin/run.cpp, src/CAinputs.hpp, CAprint.hpp, CAtimers.hpp）と論文（Rolchigo et al.）: 入力形式・出力・ログ文言は version ごとに再確認
