# MD: input

## 構成（LAMMPS 例）
- `in.lmp`（単位系・境界・力場・アンサンブル・出力）、`data.lmp`（座標・トポロジ）、力場ファイル。
- GROMACS: `.mdp`（段ごと: em/nvt/npt/md）、`.gro`、`topol.top`、`.itp`、`grompp` で `.tpr`。

## 雛形
- 雛形のコマンド・キー名は `system.code.version` のもの。version を変えたら input を再点検する（LAMMPS の fix/style 名、GROMACS の `.mdp` キー・既定値は version 依存。`plan.md`「version 依存」）。
- LAMMPS: `templates/type/lammps/`（`in.min.lmp` と、NVT/NPT/production/NVE を 1 本にした `in.run.lmp`。共通 `ff.lmp` を include）。段の差は `-v rst_in/tag/ensemble/velinit/nsteps/dump`、job 間差分は `-v temp/press/dt/seed` のみ（`in.run.lmp` 冒頭に段ごとのコマンド例）。段間は restart で連結。
- GROMACS: `templates/type/gromacs/{em,md}.mdp`（`md.mdp` が NVT/NPT/本計算/NVE の基準。段ごとの差は冒頭の表）。`gen-seed` は整数で固定。cutoff・拘束は力場の推奨値に合わせる。
- 雛形の `<...>` と力場依存値（カットオフ、`compressibility`、tc-grps）は埋めてから使う。

## 配置（DRY）
- 基準 input（`in.*.lmp`・`ff.lmp`・mdp）・力場・`submit.sh`・input 生成スクリプトは job の params の差分から作る（または symlink）。
- 複数 exp で使う力場ファイル・初期構造は`system.sources` にパス + sha256 を書く（コピーしない）。

## ガードレール（`guardrails.json`、実行は `simwb.py guard`）
- `md_ffcheck.py in.lmp [--data data.lmp]`: pair_coeff の網羅、setfl/Tersoff/SW/ReaxFF の元素・質量、bond/angle 型の整合を一括点検（input ゲートのガード。V レベルの判定ではない。exit 0/1/2 と根拠。fail 時は failure の分類の目安を出力）。
- `md_guard.py <subcmd> <dir>`: 各ルールの個別判定（exit 0/1/2）。job_dir に `in.*`（LAMMPS）が必要。GROMACS の網羅点検は未対応（`grompp` の WARNING/NOTE を 0 に）。
- 判定不能（exit 2）は人が確認して ack。error ルールは waiver（理由付き）でのみ解除。

## 点検表（dry-check）
| 項目 | 確認 |
|---|---|
| 単位系 | LAMMPS `units`（real/metal/lj）と力場・Δt・出力の単位が一致 |
| 組成 | 原子/分子数、密度（初期箱が目標密度に近い） |
| 重なり | 最短原子間距離（Packmol tolerance 2.0 Å 程度）。最小化で解消できる範囲か |
| 電荷 | 系全体の電荷 = 0（`md.charge.neutral`。非中性なら背景電荷の影響を検討）。電荷モデル（固定電荷/QEq）の記録 |
| トポロジ | 結合・角・二面角の数、未定義の bond/angle 型なし（`md.topology.types`）、未定義パラメータの警告なし（`grompp` の WARNING/NOTE） |
| 力場 | pair_style/pair_coeff が全原子型を網羅（`md.potential.pair_coverage`）、混合則（`md.mixing.rule`）、1-4 スケーリング |
| 元素対応 | ポテンシャルファイルの元素リスト・質量と data/pair_coeff が一致（`md.potential.element_map`）。多元系は全元素対・3 体組が定義済み |
| ポテンシャルの出典 | 出典・version・適用範囲（T/P/相）が system に記録、異なる出典の混在なし、MLIP は学習範囲とテスト誤差、高エネルギー衝突は ZBL 接続 |
| 静電 | PPPM/PME 精度、カットオフ、Ewald 誤差 |
| 拘束 | SHAKE/LINCS の対象と Δt の整合（H 結合拘束なしで 2 fs は不可。`md.constraint.hydrogen_dt`） |
| アンサンブル | 段ごとの fix/integrator、熱浴の時定数（100Δt 程度）、圧力浴（1000Δt 程度）。production に Berendsen なし（`md.thermostat.berendsen`） |
| seed | 速度初期化・Langevin の seed が job ごとに異なり、記録されている |
| 出力 | thermo 間隔、ダンプ間隔（相関時間より短く、容量に注意）、restart 間隔 |
| job 間差分 | vary と seed 以外の差なし |
| 初期構造 | 箱が周期境界で分子を切っていないか（`gmx check`/可視化）。LAMMPS は image flags の整合（`Inconsistent image flags` 警告なし） |
| 水・イオン | 水モデルと力場の組合せ、イオンパラメータが同一力場、剛体水は SETTLE/`fix shake` |
| 近接リスト | LAMMPS skin（既定 real: 2.0 Å）、GROMACS `verlet-buffer-tolerance` |
| 試験 | 1000 ステップで起動・エネルギー確認。LAMMPS は `lmp -in ... -skiprun`、GROMACS は `grompp` の WARNING/NOTE を 0 に |
