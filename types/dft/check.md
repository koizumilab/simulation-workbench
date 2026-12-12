# DFT: check— 検証手法

## 自動判定（V0/V1）
```bash
uv run python scripts/dft_check.py jobs/<job>/runs/<n> [--threshold V1.fmax=0.02] [--threshold V1.pmax=1.0]   # verification YAML（fail 時は failure ブロックも。exit 0/1/2）
uv run python scripts/dft_potcheck.py jobs/<job>/runs/<n>                             # PP と入力の整合（V5。POTCAR/UPF ヘッダ、元素順、ENCUT/ecut、汎関数混在）
uv run python scripts/dft_extract.py jobs/<job>/runs/<n>                             # QoI を JSON（エネルギー・力・応力・磁気モーメント・体積）
uv run python scripts/dft_conv.py --x ENCUT jobs/*/runs/1 > analysis/verification/encut.csv   # 収束試験の集計 CSV
uv run python scripts/simwb.py conv analysis/verification/encut.csv --x x --y energy_per_atom_eV --tol 0.001
```
- 対応: VASP（`OUTCAR`/`OSZICAR`/`vasprun.xml`/`vasp.out`/`pbs.log`）、QE（`pw.out` または `Program PWSCF` を含む `*.out|*.log`、`--qe-out` で指定）。
- 閾値は `thresholds.json`（`V1.fmax` eV/Å, `V1.pmax` kbar=全応力成分の最大絶対値, `V1.scf_max_iter_ratio`, `V1.mag_lost_initial_abs`/`V1.mag_lost_final_abs`）。上書きは `--threshold KEY=VALUE` > metadata.yaml `verification.thresholds` > 既定。`--fmax`/`--pmax` は `V1.fmax`/`V1.pmax` の別名。aim の許容差に合わせて上書きする。
- `V1.fmax` は緩和 run（VASP: NSW>0 かつ IBRION=1/2/3、QE: relax/vc-relax）、`V1.pmax` はセル緩和（VASP ISIF>=3、QE vc-relax）にのみ既定で適用。それ以外の run では `--threshold` で明示した場合のみ判定する。
- `dft_potcheck.py` の閾値: `V5.encut_enmax_factor`（固定セル）、`V5.encut_enmax_factor_cellrelax`（ISIF>=3 かつ NSW>0）、`V5.qe_cutoff_factor`（UPF ヘッダの推奨カットオフに対する比）、`V5.qe_ecutrho_ratio_nc`/`V5.qe_ecutrho_ratio_us`。fail は input/parameter（fix-input）。UPF は v2 ヘッダのみ対応（v1 は人が確認）。
- 判定の層: `classify_pbs`（scheduler/resource: Exit_status と pbs.log）→ アプリのログ（software/input/numerical）。fail の `failure` は最上流の層の 1 つ。判定はジョブ（`submit.sh`）に含めず結果確認時に実行する。
- 自動判定は**ログ文字列ベース**。pass でも V5（物理整合）は別途確認が要る。`evidence` の警告（`警告:` 以降）は目視する。
- `dft_conv.py` は V0/V1 が pass でない run を stderr で警告する（収束表から除外して再実行する）。

## V0 正常終了
| 確認 | VASP | QE |
|---|---|---|
| 終了マーカー | OUTCAR 末尾 `General timing and accounting informations for this job` / `Total CPU time used` | `JOB DONE.` |
| エラー | `vasp.out` / pbs.log / OUTCAR の `ERROR`, `ZBRENT: fatal error`, `Error EDDDAV`, `VERY BAD NEWS`, `internal error in subroutine`, `forrtl:`, `Segmentation fault`（`PBS: job killed` は pbs.log として scheduler/resource 層で先に判定） | `Error in routine`, `%%%%` ブロック, `S matrix not positive definite`, `too many bands are not converged`, `Maximum CPU time exceeded`（`convergence NOT achieved` は V1） |
| 出力完全性 | CONTCAR/vasprun.xml が閉じている（`</modeling>`） | XML/`.save` の完全性（`outdir/prefix.save/data-file-schema.xml`） |
| 資源 | walltime/メモリ超過（`failures.md` resource 層、`classify_pbs` が判定）。`PBS: job killed: walltime ... exceeded limit` | 同左 |
| 警告（fail にはしないが読む） | `The distance between some ions is very small`、`Your highest band is occupied at some k-points`（NBANDS 不足）、`wrap around errors`/`aliasing errors`（FFT グリッド不足: PREC/NGX）、`Reciprocal lattice and k-lattice belong to different class of lattices`（Γ 中心にする） | `c_bands: ... eigenvalues not converged`、`negative rho` |
- 実行環境別の異常: MPI の rank 数が k 点並列（KPAR/`-nk`）で割り切れない、`NBANDS` が並列数で自動調整されエネルギーが微小にずれる（V7 で扱う）。

## V1 反復収束
- **電子（SCF）**: 全イオンステップで SCF 反復数 < NELM。VASP は OUTCAR の `aborting loop because EDIFF is reached` が全ステップにある（`aborting loop EDIFF was not reached (unconverged)` があれば fail）。QE は `convergence has been achieved in N iterations`（`convergence NOT achieved after N iterations: stopping` は fail）。未収束ステップのエネルギー/力は信頼できない。
- **イオン緩和**: VASP `reached required accuracy - stopping structural energy minimisation`（NSW 到達・walltime 切れは未収束）/ QE `bfgs converged in ... scf cycles and ... bfgs steps`・`End of BFGS Geometry Optimization`（`The maximum number of steps has been reached` は未収束）。最終ステップの最大残留力 < `V1.fmax`。VASP の EDIFFG<0 は力基準、>0 はエネルギー基準（力は保証されない）。
- **セル緩和**: 応力成分 < 0.5–1 kbar（`--pmax`）。収束後に同設定で再緩和し、体積変化が小さいこと（Pulay 応力・基底の再設定）。QE vc-relax は最終 scf（`Final scf calculation at the relaxed structure`）の応力で確認。
- **選択的動力学・拘束**: 固定原子の力は 0 にならない。`dft_extract.py` の最大力・合力は全原子が対象のため、固定原子を除いて手で確認する。
- **磁性**: 最終磁気モーメントが期待配置（FM/AFM）か。緩和中に消失・反転していないか（VASP OSZICAR の `mag=`、`dft_check.py` が初期→最終を evidence に出す。QE `total magnetization`/`absolute magnetization`）。
- **SCF 速度の目安（`V1.scf_max_iter_ratio`）**: 最大 SCF 反復数/NELM が閾値以上なら evidence に要確認を付ける（verdict は変えない）。NELM の既定は VASP 60（VASP wiki `NELM`、2026-12-12 確認）、QE `electron_maxstep` 100（INPUT_PW、QE 7.5。version 依存の可能性あり）。「通常 10–30 反復」は経験則で公式の根拠なし（系・ALGO・混合で大きく変わる）。
- **失敗パターン**（category/subcategory/action は `failures.md`。「自動」= dft_check.py が付与、「手動」= 人が判断）
  | 症状 | 原因 | 対処 | category/subcategory | action |
  |---|---|---|---|---|
  | `PBS: job killed: walltime ... exceeded limit` | walltime 不足 | walltime 増・CONTCAR/WAVECAR から継続 | resource/timeout（自動） | extend |
  | `PBS: job killed: mem`、OOM、素の `Killed`（クラスタ・OS 依存の文言。VASP/QE に固定の文言なし。実機のログで確認） | メモリ不足（候補。断定しない） | 並列数・NCORE/KPAR・rank 数を調整、資源増 | resource/memory（自動） | fix-resources |
  | Exit_status<0、OUTCAR/pw 出力なし | 起動失敗 | 再投入 | scheduler/launch（自動） | rerun |
  | 入力（INCAR/POSCAR/POTCAR/KPOINTS、pw*.in）が無い | 入力の欠落 | 入力を配置 | input/missing_file（自動） | fix-input |
  | `command not found`、`error while loading shared libraries` | module/PATH 不備 | submit.sh の module load を確認 | software/missing_executable（自動） | fix-input |
  | `forrtl:`、`Segmentation fault` | 異常終了（原因不明。VASP の公式分類なし、経験的な分類。QE は user guide 5.0.0.9 に節あり、7.5） | ログ・ライブラリ・並列設定を確認 | software/crash（自動） | report |
  | `MPI_ABORT` | 最初に落ちた rank のログを探す | 原因ログから再分類 | software/mpi_abort（自動） | report |
  | `ERROR`（上記以外）、QE の他の `Error in routine`（QE の `errore` は `Error in routine <名> (<コード>):` を出力。source develop 2026-12-12） | 原因不明（ログに原因の文字列が無い） | ログ確認 | software/other（自動） | report |
  | `VERY BAD NEWS`/`internal error in subroutine`（`POSMAP` 等。VASP wiki に解説ページ無し、公式の原因・対処は要確認。下の対処は経験的） | 構造・対称性・入力値の不整合 | SYMPREC↑ か ISYM=0、構造の対称性を整える | input/parameter（自動） | fix-input |
  | QE `S matrix not positive definite` / `cdiaghg`（`cdiaghg`/`rdiaghg` が出力。QE user guide 5.0.0.7、7.5・LAXlib `cdiaghg.f90` develop 2026-12-12） | 原子位置・構造の誤り、PP の不良（ゴースト・USPP の電荷密度が非正）、部分空間対角化の失敗（公式の分類）。ライブラリ起因もありうる（他アーキテクチャで再現しない/微小変更で消える場合） | 構造・PP を確認、diagonalization='cg' か 'paro'、必要なら BLAS/LAPACK を変えて再現確認 | input/parameter（自動） | fix-input |
  | QE namelist 構文エラー（`Error in routine read_namelists`、`bad line in namelist &<名>: "<行>" (error could be in the previous line)`。source `Modules/read_namelists.f90` develop 2026-12-12） | 入力の書式誤り | pw.in を修正 | input/syntax（自動） | fix-input |
  | `ZBRENT: fatal error` | 線探索の失敗 | CONTCAR から再開、IBRION=1/3、POTIM↓ | numerical/nonconvergence（自動） | fix-input |
  | `EDDDAV`/`Sub-Space-Matrix` | 対角化不安定 | ALGO=Normal/Fast 切替、NBANDS 増、PREC=Accurate | numerical/instability（自動） | fix-input |
  | QE `too many bands are not converged` | 対角化の閾値が粗い | diago_thr_init↓、diagonalization='david' → 'cg' | numerical/nonconvergence（自動） | fix-input |
  | `BRMIX: very serious problems`（VASP wiki に解説ページ無し、公式の原因・対処は要確認。VASP forum 事例は ISTART=1・IMIX=1・k 点増・Γ 中心など様々で非公式。下の原因・対処は経験的） | 電荷密度の混合破綻（初期構造不良・格子の対称性） | 構造・POSCAR 再点検、ISYM=0、ICHARG/ISTART 見直し | numerical/divergence（自動） | fix-input |
  | SCF が振動・NELM 到達（`EDIFF was not reached`、QE `convergence NOT achieved`） | 混合不安定（磁性・金属表面・大セル） | VASP: ALGO=All/Damped、AMIX↓・BMIX↓、AMIX_MAG/BMIX_MAG、ISMEAR/σ 見直し、NELMDL。QE: mixing_beta↓（0.1–0.3）、mixing_mode='local-TF'、electron_maxstep↑、smearing 追加 | numerical/nonconvergence（自動） | fix-input |
  | イオン緩和が NSW/nstep 到達 | 緩和ステップ不足・力の許容が厳しい | NSW↑、CONTCAR から継続、POTIM・EDIFFG 見直し | numerical/nonconvergence（自動） | fix-input |
  | 最大力 > `V1.fmax`、応力 > `V1.pmax` | 緩和が未収束 | 継続・POTIM↓・Pulay 応力対策で再緩和 | numerical/nonconvergence（自動） | fix-input |
  | 終了マーカーなし・原因ログなし | 不明（手動停止・qdel など） | pbs.log・qstat -xf を照合 | unknown（自動） | report |
  | `Your highest band is occupied`（警告のみ） | NBANDS 不足 | NBANDS 増 | numerical/nonconvergence（手動） | fix-input |
  | `Reciprocal lattice and k-lattice belong to different class`（警告のみ） | 六方晶などで MP メッシュ | Γ 中心メッシュ（KPOINTS.gamma） | input/parameter（手動） | fix-input |
  | QE `c_bands: eigenvalues not converged` 多発（警告のみ） | 対角化の閾値が粗い | diago_thr_init↓、diagonalization='david' → 'cg' | numerical/nonconvergence（手動） | fix-input |
  | 緩和でエネルギーが上昇 | 力の不正確（EDIFF 粗い）・POTIM 過大 | EDIFF を 1 桁下げる、POTIM↓ | numerical/instability（手動） | fix-input |
  | 原子が異常接近・構造崩壊 | 初期構造誤り・POTCAR 順序誤り | POSCAR/POTCAR 順を再点検 | input/parameter（手動） | fix-input |
  | 磁気モーメント消失（`V1.mag_lost_*`。verdict は変えない） | 初期 MAGMOM 不足・混合 | MAGMOM 増、ISPIN=2 継続、制約磁化（QE: starting_magnetization 増） | numerical/nonconvergence（手動判断） | fix-input |
  | 緩和が局所極小に停滞（対称性固定） | 対称性が構造変化を禁止 | ISYM=0 で小さな摂動を与え再緩和 | physical/nonphysical（手動判断） | redesign |

## V2 離散化収束（convergence exp / depends_on）
- **手順**: ① 1 変数ずつ掃引（他は十分高く固定）→ ② `dft_conv.py` で CSV → ③ `simwb.py conv --tol` → ④ 採用値は収束水準の 1 段上 → ⑤ 採用値の組合せで最終確認（ENCUT・k を同時に採用値にして QoI が変わらないか）。
- **QoI の選び方**: 絶対エネルギーでなく目的の QoI（エネルギー差・格子定数・応力・力・ギャップ）で判定する。系統誤差が相殺するため。ただし QoI の計算に必要な別 job（参照状態）も同じ設定で収束を確認する。
- **ENCUT/ecutwfc**: |ΔQ| < tolerance。応力は全エネルギーより収束が遅い（Pulay）→ セル緩和では応力も確認。VASP は ENCUT 変化で基底数が変わり E–ENCUT 曲線は単調（変分）に下がるのが正常。単調でなければ PREC/PAW 設定や FFT を疑う。
- **k 点**: 密度（KSPACING [Å⁻¹] または k 点数×原子数 = KPPRA）で掃引。金属は smearing と組で収束。半導体は粗くても収束が速いが DOS/ギャップには別に密な k。異方セルはセル長に応じたメッシュで密度を揃える。
- **smearing**: σ→0 外挿（VASP `energy(sigma->0)`）と自由エネルギーの差が < 1 meV/atom、MP 法なら `entropy T*S` が < 1 meV/atom。ISMEAR=1/2 で σ を掃引し力・応力への影響も見る。
- **FFT グリッド / PREC**: 力の精度に影響。`wrap around errors` 警告なし。LREAL=.FALSE. を基準にし、大セルで LREAL=Auto を使うなら実空間射影の誤差を逆空間射影との差で確認（V2 に記録）。
- **QE**: ecutwfc に加え ecutrho（NC は 4×ecutwfc が既定、USPP/PAW は 8–12×ecutwfc）も掃引。`dft_conv.py --x ecutwfc` / `--x ecutrho`。
- **スーパーセル・スラブ・真空**: V4 を参照。
- **PP/PAW**: 同じ元素で複数の PP（標準/_pv/_sv, GW 用）を比較（V2 相当の感度、または V6 の Δ-gauge）。
- **振動収束（非単調）** の場合は最後 3 水準の振れ幅を不確かさとする。ENCUT 離散化では Richardson 外挿は使わない（指数的収束で次数一定ではない）。
- 数値の置き場: `analysis/verification/*.csv`、判定は metadata.yaml `verification.exp_level.V2`（エビデンスに `|ΔE|=… meV/atom (jXX→jYY)`）。

## V3 統計収束
- 基本は **n/a**（決定論的）。AIMD（VASP IBRION=0 / QE `calculation='md'`）を含む場合のみ必須:
  - 平衡化区間の除去、`simwb.py blockavg` で T・E・圧力・QoI の SE（OSZICAR の `T=`, `E=` 列などを抜き出して使う）。
  - 独立初期配置・乱数 seed（VASP `RANDOM_SEED`）で n ≥ 3。
  - NVE のエネルギードリフトは V5。
- 構造サンプリング（SQS・複数配置の平均）は配置間の分散を V3 として扱い、独立な配置数を記録。

## V4 系サイズ・領域
- 欠陥/不純物: スーパーセル 2–3 サイズで形成エネルギーを計算し 1/L（荷電系は 1/L + 1/L³）外挿。荷電欠陥は Freysoldt（FNV）補正・電位整列（`ΔV`）。単純な補正後に L 依存が残らないかを確認。
- スラブ: 層数・真空厚で表面エネルギー（線形フィット法: E_slab(n) vs n の傾きで E_bulk を決める、Fiorentini–Methfessel）を確認。真空厚は静電ポテンシャルが真空領域で平坦になること。非対称スラブ・極性面・吸着は双極子補正（VASP LDIPOL/IDIPOL、QE `tefield`/`dipfield`）の要否。固定する下層の層数。
- 吸着: 被覆率（表面セルサイズ）依存、スラブ層数、吸着分子間相互作用の周期像。
- 分子・孤立系: 箱サイズ（長距離項、対称性の低下）。
- 磁性: 反強磁性配置を表せる最小セルか。
- 数値化: 「系サイズ水準 vs QoI」の表を `dft_conv.py`（`--x` に job.yaml の params 名）で作り `simwb.py conv`。

## V5 物理整合
- 力の総和 ≈ 0（並進不変性。`dft_extract.py` の `net_force_eV_A`。固定原子・外場がなければ`V5.net_force_max` を目安（thresholds.json、スクリプト未実装） — 要検証）、応力テンソル対称。
- **物理的妥当性のガードレール**（`guardrails.json` の `dft.phys.*`）: 有限性・非負・合力≈0・原子体積/形成エネルギー/格子定数の桁（builtin、`dft_extract.py --csv` の出力）、電子数・空間群・磁気モーメント・フォノン虚振動・Born 安定性（剛性行列の正定値）・EOS フィット（script `dft_guard.py`）。許容差は thresholds.json の `V5.*`。
- **PP・汎関数の整合**: `dft_potcheck.py`（V5）で POTCAR/UPF のヘッダと入力を照合。PP の生成汎関数が計算汎関数と一致、全元素で同じ生成汎関数・同じセット。PP の更新・差し替えがあれば再計算。
- 対称性: 期待する空間群が保持されたか（spglib, symprec=1e-5〜1e-3 で比較、`ISYM` の影響）。緩和後に対称性が下がっていないか。
- 電子数・電荷中性、占有（部分占有の有無・バンドギャップの有無が期待通りか）。金属/絶縁体の判定が期待と一致するか。
- 磁気: 総モーメント・原子別モーメントが ISPIN/MAGMOM の初期配置と整合。FM/AFM の安定性比較は複数の初期値から。
- 弾性定数: Born 安定性条件（立方晶 C11 > |C12|, C44 > 0, C11 + 2C12 > 0）。対称性に応じた条件は別途。ひずみ幅が線形域であること（±0.5% と ±1% で一致）。
- フォノン: 虚振動なし（Γ 点の音響モードは ≈0）、ASR。
- 状態方程式: E–V を Birch–Murnaghan でフィットし B0, B0' が妥当、残差小（フィット範囲を変えて B0 が安定）。
- AIMD（NVE）: 全エネルギーのドリフトが小さい。NVT は温度揺らぎ。
- バンド/DOS: バンド分散の連続性、k パスが対称性に合う、DOS の積分が電子数に一致。

## V6 検証（validation）
- 格子定数（実験 vs 汎関数の典型誤差: LDA −1〜2%, PBE +1〜2%）、体積弾性率、凝集エネルギー、形成エンタルピー（Materials Project/OQMD と同設定で比較）、磁気モーメント、バンドギャップ（GGA は過小評価: HSE/GW 参照）。
- 既知系（ベンチマーク）で同じ手順を流し、文献値を再現できるかを先に確認。同一 PP・汎関数の公開データ（Δ-gauge の EOS 参照値、Materials Project, OQMD, NOMAD）との差で判断。
- **PP の転移性（V6）**: 使う PP で単体（または代表化合物）の格子定数・体積弾性率・必要なら磁気モーメントを計算し、参照値（実験・全電子計算）と比較。標準 PP と半内殻入り PP で差を見る（差が QoI の許容差を超えるなら半内殻入りを採用）。QE は SSSP の検証値・PseudoDojo の報告と照合。ゴースト状態は単体のバンド/DOS に不自然な低エネルギー状態がないか、別 PP との比較で確認（判定基準は要確認）。半内殻が必要な条件: 高圧・短い結合長・電荷移動が大きい系（アルカリ・アルカリ土類・前期遷移金属を含む系）。
- Δ-gauge（Lejaeghere et al., Science 2016）: PP/コードの精度の目安。単体元素の EOS を同汎関数の参照（all-electron）と比べる。
- コード間比較: VASP と QE（同汎関数）で差が許容内か。PP の違いが支配的であることに注意。
- 実験値は温度・ZPE・測定条件の差（0 K 外挿か室温か）を揃える。
- 差分量（吸着・形成）は絶対値でなく文献の差分と比較し、参照状態・補正の定義を一致させる。

## V7 再現性
- 同 input の再実行でエネルギー差 < `V7.energy_rerun_diff`（並列数変更時は `V7.energy_rerun_diff_parallel`）。目安（thresholds.json、スクリプト未実装）であり、QoI の許容差が支配する。
- コード version（`system.code.version`）・PP（POTCAR の `TITEL`/`VRHFIN` 行、UPF の md5。パス + ハッシュで参照）・コンパイラ・MPI 並列数（KPAR/NCORE/`-nk`）を system に記録。
- 別ビルド（CPU/GPU）・別 version での再実行はエネルギーがずれ得るので、`V7.energy_rerun_diff_parallel` 内か、QoI（差）で許容差内かで判定する。version が違えば別 exp。
- ISTART/ICHARG（WAVECAR 再利用の有無）で最終エネルギーが変わらないこと。多重局所解（磁性・+U）は初期値を変えて最低エネルギー解を確認（V1 の磁性と併記）。
- 乱数: AIMD の seed。

## 参考
- VASP Wiki: Convergence, ENCUT, KPOINTS, ISMEAR / QE: pw.x input description
- Lejaeghere et al., Science 351, aad3000 (2016)
- Freysoldt, Neugebauer, Van de Walle, PRL 102, 016402 (2009)
