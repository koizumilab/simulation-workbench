# DFT: plan（P1–P3）

## system のキー
```yaml
system:
  description: ""          # 例: fcc Al 中の Cu 置換
  structure: {source: "", formula: "", natoms: null, supercell: ""}   # source: ICSD/MP-ID/文献
  code: {name: VASP, version: ""}
  functional: PBE          # LDA/PBE/PBEsol/SCAN/r2SCAN/HSE06 ...
  pseudopotential: {set: "", files: [], valence: {}}  # set: PAW_PBE 版 / SSSP efficiency|precision / PseudoDojo。files: POTCAR の TITEL 行 or UPF 名 + md5。valence: 元素ごとの価電子（_pv/_sv/_d 等）
  spin: {polarized: false, magmom: {}, soc: false}
  hubbard_u: {}            # {Fe: {L: 2, U: 4.0}}（出典）
  vdw: none                # D3/D3BJ/optB86b-vdW ...
  sources: []
```

## 典型的な exp
| kind | vary | QoI | tolerance 目安 |
|---|---|---|---|
| convergence | ENCUT（例 300–700 eV, 50 刻み） | 全エネルギー/原子、目的のエネルギー差、応力 | 1 meV/atom（差: 1–5 meV）、応力 0.5 kbar |
| convergence | k 点密度（KSPACING 0.5→0.15 Å⁻¹ or N×N×N） | 同上 | 1 meV/atom |
| convergence | smearing 幅 σ（金属）| 自由エネルギー − 外挿 E(σ→0) | 1 meV/atom |
| convergence | 真空層厚・スラブ層数 | 表面エネルギー・吸着エネルギー・仕事関数 | 0.01 J/m², 0.02 eV |
| convergence | スーパーセルサイズ | 欠陥形成エネルギー・偏析エネルギー | 0.02–0.05 eV |
| calibration | U 値・汎関数 | 格子定数・ギャップ・形成エンタルピー vs 実験 | 参照値の誤差程度 |
| comparison | 組成・サイト・構造・吸着種 | 形成/吸着/偏析エネルギー、障壁 | depends_on で保証 |

## verification.required の推奨
| kind | required |
|---|---|
| convergence | V0, V1, V2（または V4） |
| calibration | V0, V1, V6 |
| comparison | V0, V1, V5（+ depends_on で V2/V4） |
| AIMD を含む | + V3 |

## 追加の exp 種別
| kind | vary | QoI | tolerance 目安 |
|---|---|---|---|
| convergence | PP の種類（標準/_pv/_sv） | 格子定数・エネルギー差・磁気モーメント | 目的の QoI の許容差 |
| convergence | 緩和の許容（EDIFFG）・SCF 許容（EDIFF） | 最終エネルギー・力 | 0.1–1 meV/atom |
| comparison | 磁気配置（FM/AFM/NM） | 配置間エネルギー差 | 局所解の確認（V1/V7） |
| comparison | NEB 画像数・バネ定数 | 障壁 | 障壁の許容（0.02–0.05 eV 目安、要調整） |

## PP（擬ポテンシャル）の選定（system.pseudopotential に理由まで記録）
| 観点 | 基準 |
|---|---|
| 種類と版 | VASP: PAW_PBE の版（POTCAR の TITEL 日付）を exp 内で統一。QE: SSSP（efficiency / precision）または PseudoDojo（standard / stringent）のセット名と版。元素ごとに別セットを混ぜない |
| 生成汎関数 | 計算汎関数と PP の生成汎関数を一致させる（PBE 計算に LDA 生成 PP を使わない）。PBEsol・SCAN・HSE の PP の扱いは版依存（要確認: 使用コードの推奨 PP） |
| 半内殻（_pv/_sv/_d） | アルカリ・アルカリ土類・前期遷移金属・13–14 族 d 電子（Ga/In/Ge の _d 等）は半内殻入りを基本に検討。高圧・短い結合長・電荷移動が大きい系・磁性や +U を扱う遷移金属は特に。選択はコード公式の推奨 PP 一覧に従い（要確認: 版で異なる）、標準版との差を PP 比較 exp（convergence/PP の種類）で QoI に対して確認 |
| 用途別 PP | GW・光学・ハードな H（H_h 等）は専用 PP。通常計算用と混在させない |
| カットオフ | VASP: 最大 ENMAX 以上（セル緩和は ×1.3 以上）。QE: SSSP の元素別推奨 ecutwfc/ecutrho の最大値、または UPF ヘッダの推奨値以上 |
| 転移性 | 単体（または代表化合物）の格子定数・体積弾性率を参照値（実験・全電子計算・Δ-gauge の参照）と比較。Δ-gauge（Lejaeghere 2016）が参照より大きい PP は避ける |
| ゴースト状態 | 単体のバンド構造/DOS に不自然な低エネルギー状態がないか、別の PP との比較で確認（要確認: 判定基準はコード・PP 依存） |
- 自動点検: `scripts/dft_potcheck.py`（元素順・ENCUT/ecut・生成汎関数の混在）。転移性・半内殻の妥当性は自動判定せず check.md V6 で人が確認。

## 元素の組み合わせで変わる計算条件
| 含まれる元素・系 | 注意 |
|---|---|
| 硬い元素（O, N, F, C, H） | ENCUT は含まれる元素の**最大 ENMAX**で決まる。酸化物・窒化物・水素化物は金属単体の収束値を流用しない。比較する job は全て同じ ENCUT（最大の系に合わせる） |
| 遷移金属酸化物・f 電子系 | +U を使うか、使うなら U 値と出典（`system.hubbard_u`）。U を入れる化合物と入れない化合物（金属単体など）のエネルギーを混ぜると不整合（Materials Project の GGA/GGA+U 混合補正: Jain et al., PRB 84, 045115 (2011) を参照。補正の要否は要確認）。f 電子は +U か f-in-core PP の選択も記録 |
| 磁性元素（Fe, Co, Ni, Mn, Cr） | ISPIN=2 と初期磁気配置（MAGMOM）。FM/AFM/NM の候補を vary か fixed か決める（Cr, Mn は AFM が基底状態になり得る）。複数の初期値から最低エネルギー解を確認（V1/V7） |
| 重元素（Pb, Bi, Pt, Au, 希土類・アクチノイド等） | SOC の要否（VASP: LSORBIT と非コリニア版 / QE: noncolin・lspinorb と相対論 PP）。SOC の有無を比較 job 間で揃える |
| 層状物質・分子結晶・吸着系 | vdW 補正（D3: VASP IVDW=11、D3-BJ: IVDW=12 / vdW-DF 系）。同一 exp 内で統一し `system.vdw` に記録。QE の指定は要確認（版依存） |
| 金属と絶縁体が混在（吸着・界面・欠陥） | smearing を job 間・参照状態間で統一。金属向け（MP/Gauss, σ 小さめ）を基準にし、`E(σ→0)` と自由エネルギーの差を確認。参照状態（孤立分子・バルク）にも同じ設定 |
| アルカリ・アルカリ土類 | 半内殻入り PP を基本検討（上表） |
| 分子参照（O2, N2, H2 など） | GGA での既知誤差（O2 の結合エネルギー過大など）。補正を使うなら出典と補正量を記録（Wang et al., PRB 73, 195107 (2006); Jain 2011。値は要確認）。ボックスサイズ・スピン（O2 は三重項）も確認 |
| 水素を含む系 | 零点エネルギー（ZPE）補正の要否（反応エネルギー・吸着エネルギーで効く）。フォノン/振動数計算の job を設計に含める。同位体（D）で ZPE が変わる |

## ガードレール（`guardrails.json`、実行器は `simwb.py guard`）
上の注意事項のうち機械判定できるものは script ルール、できないものは manual（人が ack を記録）。error はゲートを止め（waiver で理由付き解除のみ）、warn は記録して続行。元素集合は `elements.json`（出典・要確認注記付き）、閾値は `thresholds.json`。
| id | gate | severity | 判定 |
|---|---|---|---|
| `dft.pp.encut_enmax` | input | error | `dft_guard.py pp-encut` |
| `dft.pp.hard_element_encut` | input | error | `dft_guard.py hard-encut` |
| `dft.pp.element_order` | input | error | `dft_guard.py pp-order` |
| `dft.pp.functional_mix` | input | error | `dft_guard.py pp-functional` |
| `dft.convergence.adopted_match` | input | error | `dft_guard.py adopted-match` |
| `dft.magnetic.ispin` | input | warn | `dft_guard.py magnetic-ispin` |
| `dft.smearing.tetrahedron_relax` | input | warn | `dft_guard.py smearing` |
| `dft.soc.heavy_element` | design（exp） | warn | `dft_guard.py soc-record` |
| `dft.hubbard.system_record` | design（exp） | warn | `dft_guard.py hubbard-record` |
| `dft.hubbard.mixed_energy` | analyze（exp） | warn | `dft_guard.py hubbard-mix` |
| `dft.pp.semicore_choice` | input | warn | `dft_guard.py semicore` |
| `dft.pp.transferability` | check（exp） | warn | manual |
| `dft.smearing.metal_insulator` | design（exp） | warn | manual |
| `dft.vdw.record` | design（exp） | warn | manual |
| `dft.molecule.reference_correction` | analyze（exp） | warn | manual |
| `dft.hydrogen.zpe` | analyze（exp） | warn | `dft_guard.py hydrogen-zpe` |
| `dft.phys.finite` | check | error | builtin `phys.finite` |
| `dft.phys.nonneg` | check | error | builtin `phys.nonneg` |
| `dft.phys.net_force_zero` | check | warn | builtin `phys.range` |
| `dft.phys.volume_per_atom` | check | warn | builtin `phys.plausible` |
| `dft.phys.formation_energy` | analyze（exp） | warn | builtin `phys.plausible` |
| `dft.phys.lattice_constant` | analyze（exp） | warn | builtin `phys.plausible` |
| `dft.phys.electron_count` | check | error | `dft_guard.py electron-count` |
| `dft.phys.symmetry_preserved` | check | warn | `dft_guard.py symmetry` |
| `dft.phys.magmom_expected` | check | warn | `dft_guard.py magmom` |
| `dft.phys.phonon_imaginary` | analyze（exp） | error | `dft_guard.py phonon` |
| `dft.phys.born_stability` | analyze（exp） | error | `dft_guard.py born` |
| `dft.phys.eos_fit` | analyze（exp） | warn | `dft_guard.py eos` |
- `dft.phys.*` は物理的妥当性（core `physical-validity.md`）。builtin は `dft_extract.py <run> --csv > runs/<n>/qoi.csv`（と exp の `analysis/qoi.csv`: formation_energy_eV_per_atom, lattice_constant_A）を読む。フォノン・弾性・EOS は `analysis/phonon_freqs.csv`（freq_THz）、`elastic.csv`（c11..c66 GPa）、`eos.csv`（volume_A3, energy_eV, natoms）を置く。
- `adopted-match` は収束 exp の `conclusion.adopted: {encut: 520, kspacing: 0.3, kmesh: [8,8,8]}`（QE は ecutwfc/ecutrho）を参照する。採用値を収束 exp の結論として必ず記録する（未記録は unknown）。vary に含まれるキーは比較しない。
- `system.hubbard_u`: +U を使う場合 `{Fe: {L: 2, U: 4.0, source: ...}}`、使わない場合は `none` と理由。空 `{}` は未記録扱い。

## 共有資源（DRY）
- job には vary の差分（params）だけを持たせる（`templates/type/INCAR`・`pw.in` が雛形）。
- 複数 exp で使う PP は `system.pseudopotential.files` にパスとハッシュ（md5/sha256）で参照する（POTCAR はライセンス上コミットしない。コピーしない）。

## 設計上の注意
- ENCUT は最も硬い PP の ENMAX 以上が最低条件、体積が変わる緩和（ISIF=3）は ENMAX × 1.3 以上（VASP Wiki の推奨）。Pulay 応力のため応力の収束も確認。
- **収束試験の順序**: ① ENCUT/ecutwfc（k は中程度で固定）→ ② k 点（ENCUT は採用値）→ ③ smearing → ④ 構造依存の寸法（真空・層数・スーパーセル）→ ⑤ 組合せの最終確認。QoI は目的のエネルギー差/応力で判定。
- 収束試験の job は `dft_conv.py` が拾えるよう vary 値を INCAR/pw.in のキーまたは job.yaml `params` に同名で記録する。
- 試験コスト: 小さい単位胞で行い、スーパーセル・スラブには k 点密度・ENCUT を持ち込む（セルが変わっても密度基準で揃える）。
- 比較する job 間で ENCUT・PP・k 点密度（Å⁻¹ 基準）・smearing を揃える。
- 欠陥・荷電系は有限サイズ補正（Makov–Payne, Freysoldt）を設計に含める。
- 磁性: 初期磁気配置（FM/AFM の候補）を vary に入れるか fixed にするか明示。
