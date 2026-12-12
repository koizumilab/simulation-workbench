# 未確定事項: dft

件数: 19
コード: VASP, Quantum ESPRESSO, その他平面波/局在基底コード

## setup.md

- `types/dft/setup.md:9` 3. QE の version・ビルド: module 名または `pw.x` の出力ヘッダ（smoke test の出力から取得）。GPU 対応ビルドか（要確認）。
- `types/dft/setup.md:12` ビルド手順（QE のみ・OSS 骨子。要確認: version・オプション名）
- `types/dft/setup.md:22` VASP / `vasp_std` 等 / OpenACC ビルド（要確認: 研究室のビルド有無）
- `types/dft/setup.md:23` QE / `pw.x` / CUDA 対応ビルド（要確認）
- `types/dft/setup.md:24` 資源 / `ncpus`・`mpiprocs`・`ompthreads` / `ngpus`（1 rank = 1 GPU が基本。要確認）

## properties.md

- `types/dft/properties.md:24` 実験格子定数は測定温度を記録（DFT は 0 K 付近、ゼロ点運動・熱膨張補正の有無で数 % の差になりうる。補正の要否は要確認）。比較は同じ相・磁気状態・スピン配置で行う。
- `types/dft/properties.md:27` 単位: eV・Å 表記が慣用。value は SI に換算し、元値・元単位を note に残す（換算係数は CODATA 値を使う。丸め差は要確認）。

## plan.md

- `types/dft/plan.md:43` …・Be_sv と _GW は不要。O_GW は例外）。QE の SSSP/PseudoDojo と汎関数の対応は未確認（要確認）…
- `types/dft/plan.md:61` 分子参照（O2, N2, H2 など） / GGA での既知誤差（O2 の結合エネルギー過大など）。補正を使うなら出典と補正量を記録（Wang et al., PRB 73, 195107 (2006); Jain 2011。補正量の数値は公式 docs に記載がなく確認できていない（要確認）。MP の現行 docs …

## check.md

- `types/dft/check.md:35` **SCF 速度の目安（`V1.scf_max_iter_ratio`）**: 最大 SCF 反復数/NELM が閾値以上なら evidence に要確認を付ける（verdict は変えない）。NELM の既定は VASP 60（VASP wiki `NELM`、2026-12-12 確認）、QE `electron_…
- `types/dft/check.md:47` `VERY BAD NEWS`/`internal error in subroutine`（`POSMAP` 等。VASP wiki に解説ページ無し、公式の原因・対処は要確認。下の対処は経験的） / 構造・対称性・入力値の不整合 / SYMPREC↑ か ISYM=0、構造の対称性を整える / input/para…
- `types/dft/check.md:53` `BRMIX: very serious problems`（VASP wiki に解説ページ無し、公式の原因・対処は要確認。VASP forum 事例は ISTART=1・IMIX=1・k 点増・Γ 中心など様々で非公式。下の原因・対処は経験的） / 電荷密度の混合破綻（初期構造不良・格子の対称性） / 構造・POS…
- `types/dft/check.md:110` …報告と照合。ゴースト状態は単体のバンド/DOS に不自然な低エネルギー状態がないか、別 PP との比較で確認（判定基準は要確認）。半内殻が必要な条件: 高圧・短い結合長・電荷移動が大きい系（アルカリ・アルカリ土類・前期遷移金属を含む系）。…

## analyze.md

- `types/dft/analyze.md:12` …、2026-12-12）。`energy(sigma->0)` の定義は公式 wiki・tutorial で確認できず（要確認。VASP forum では 0 への外挿値とされる）。QE の `total energy` は VASP の `free energy TOTEN` に対応する。…

## scripts/

- `types/dft/scripts/dft_common.py:297` return sc.Failure(cat, sub, desc + ("" if sure else "（要確認）"),
- `types/dft/scripts/dft_env.py:14` 値は出さず存在のみ。VASP_PP_PATH / ESPRESSO_PSEUDO は慣習的な名前（要確認: 研究室の運用）
- `types/dft/scripts/dft_env.py:41` "note": "version・GPU ビルドか（vasp_gpu = OpenACC ビルド）・MPI/OpenMP ビルドは手で確認（setup.md）。VASP_PP_PATH は ASE 等の慣習で VASP 本体は読まない（要確認）",

## thresholds.json

- `types/dft/thresholds.json:19` "note": "最大 SCF 反復数/NELM がこれ以上なら evidence に要確認を付ける（verdict は変えない）。VASP のみ"
- `types/dft/thresholds.json:31` "note": "最終値の絶対値がこれ未満なら磁気モーメント消失の疑い（evidence に要確認。verdict は変えない）"
