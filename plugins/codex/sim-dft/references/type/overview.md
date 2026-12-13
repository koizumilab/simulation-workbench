# DFT の phase の特徴

- **決定論的**: 同じ入力なら同じ結果。V3（統計）は通常 n/a（AIMD を除く）。
- **収束試験が本番の前提**: ENCUT/ecutwfc・k 点・smearing・真空層・スラブ厚・スーパーセルを convergence exp で先に確定し、comparison exp は `depends_on` で参照する。
- **job 内の多段計算**: 構造緩和 → 静的 SCF → NSCF（DOS/バンド）→ 物性（フォノン、NEB 等）。段ごとに V0/V1 を確認する。段は 1 job 内の連続ステップか、`-W depend=afterok` の連鎖。
- **環境と version**: コード（VASP/QE）の version・ビルド種別・GPU・資源上限は `environment.yaml`（`setup.md` で整備）が正本。version・PP 集合・汎関数が違う結果は比較しない（`plan.md`「version 依存」）。GPU/CPU ビルドで全エネルギーが小さくずれ得るので、比較する job は同じビルドに固定する。
- **ツール**: `scripts/dft_check.py`（V0/V1 判定）、`dft_extract.py`（QoI 抽出）、`dft_conv.py`（収束試験の CSV）、`dft_potcheck.py`（PP と入力の整合）。基準 input 雛形（INCAR / pw.in）は `templates/type/`。
- **差分量で比較**: 形成エネルギー・吸着エネルギー・障壁などはエネルギー差。差分で誤差が相殺されるため、許容差は「絶対エネルギー」でなく「QoI（差）」で判定する。同一 ENCUT・同一 PP・同等 k 点密度を全 job で揃える（fixed）。

| phase | DFT で特に注意すること |
|---|---|
| aim（design-aim） | QoI はエネルギー差・格子定数・バンドギャップ・障壁など。汎関数の系統誤差（GGA のギャップ過小評価等）を許容差と区別 |
| system（collect-properties / define-system） | 汎関数・PP/PAW・磁性・+U・vdW 補正・構造の出典（ICSD/MP ID） |
| design（design-conditions） | hypothesis（vary が QoI をどう動かすか）。convergence exp の有無。スーパーセル・k 点の整合（同一密度） |
| input（prepare-inputs / verify-inputs） | POSCAR/構造の対称性・原子数、MAGMOM、ISPIN、k メッシュ生成法 |
| run（run-jobs） | MPI/OpenMP・NPAR/KPAR 等の並列設定、緩和の多段連鎖 |
| check（verify-results） | SCF・イオン緩和の収束、力/応力、Pulay 応力、磁気モーメント、対称性。`scripts/dft_check.py` で V0/V1 を自動判定 |
| analyze（discuss-results） | 参照状態の定義、化学ポテンシャル、補正（スピン軌道・ZPE・有限サイズ電荷補正） |
