# MD の phase の特徴

- **統計的**: QoI は時間/アンサンブル平均。V3（平衡化・統計収束）が中心。独立試行（seed・初期配置）を設計に含める。
- **input が重い**: 系の構築（充填・溶媒和・界面作成・力場パラメータ割当）自体が作業の大半。構築スクリプトを exp に残す。
- **run は多段**: エネルギー最小化 → NVT 平衡化 → NPT 平衡化 → 本計算（production）。段ごとにチェックし、本計算のみ解析に使う。
- **check → run の extend ループ**: 統計不足は input を変えずに継続（restart）で解決するのが基本。

- **環境と version**: LAMMPS/GROMACS の version・バックエンド（CPU/GPU/KOKKOS）・精度・資源上限は `environment.yaml`（`setup.md` で整備）が正本。version・バックエンド・精度が違う結果は同じ比較に混ぜない（`plan.md`「version 依存」）。軌跡は並列数・バックエンドで分岐するので、比較は統計量で行う。

| phase | MD で特に注意すること |
|---|---|
| aim（design-aim） | QoI は平均量（密度・拡散係数・粘度・RDF・自由エネルギー・応力–ひずみ）。tolerance は統計誤差（SE）で決める |
| system（collect-properties / define-system） | 力場/MLIP（出典・適用範囲）、分子数・組成、電荷モデル、水モデル |
| design（design-conditions） | アンサンブル・T/P・長さ・seed 数・系サイズ。平衡化時間の見積もり |
| input（prepare-inputs / verify-inputs） | 構築（Packmol, moltemplate, CHARMM-GUI, Atomsk）、重なり、電荷中性、トポロジ |
| run（run-jobs） | 最小化→平衡化→本計算の連鎖、restart ファイル、出力間隔 |
| check（verify-results） | エネルギー保存、温度/圧力分布、平衡化検出、ブロック平均、seed 間ばらつき |
| analyze（discuss-results） | 相関関数・揺動散逸、有限サイズ補正（拡散係数 Yeh–Hummer） |
