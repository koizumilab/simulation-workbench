# 未確定事項: dem

件数: 41
コード: LAMMPS (GRANULAR), LIGGGHTS, YADE, EDEM, MercuryDPM, その他

## setup.md

- `types/dem/setup.md:3` 前提（研究室）: 主コードは **LAMMPS（GRANULAR パッケージ）**。GPU は NVIDIA のみ（型番混在）。LIGGGHTS・YADE は既存記述（`input.md`）に従い、所在確認のみ。**ビルド済み LAMMPS の有無は要確認**（無ければ下のビルド骨子）。
- `types/dem/setup.md:9` 3. KOKKOS/GPU を使う場合のみ: ビルド時の arch。**GRANULAR の全 style が GPU/KOKKOS 対応とは限らない**（要確認: 使う pair/fix の対応状況は LAMMPS 公式 doc の style 表）。
- `types/dem/setup.md:12` ビルド手順（OSS・骨子。未ビルドの場合のみ。要確認: version・オプション名）
- `types/dem/setup.md:19` GPU/KOKKOS は別バイナリに分けると管理しやすい（型番ごとに別ビルド）。arch の指定方法は要確認。
- `types/dem/setup.md:25` 資源 / `ncpus`・`mpiprocs` / `ngpus` 追加（要確認: 1 rank = 1 GPU か）
- `types/dem/setup.md:26` 起動 / `mpiexec lmp -in` / `-sf gpu -pk gpu <N>` / `-k on g <N> -sf kk`（要確認）

## properties.md

- `types/dem/properties.md:29` 摩擦係数は測定法（静止/動摩擦、傾斜板/せん断箱）で値が違う。転がり抵抗・ねじりは接触モデル（`rolling` / `twisting` の種類）ごとに定義・次元が異なるため、モデル名を note に書き、LAMMPS の定義との対応は要確認。

## input.md

- `types/dem/input.md:5` …の `LAT=1` は側方応力サーボ（三軸）。いずれも実機未検証で、構文は使用 versionの manual で確認（要確認）。…
- `types/dem/input.md:9` 前提: GRANULAR パッケージ入りのビルド（`lmp -h`）。version で構文が変わる箇所は要確認。
- `types/dem/input.md:13` 基本 / `units si` / `atom_style sphere` / `atom_modify map array` / `newton off`（examples/pour 準拠。on でも動くかはversion 依存・要確認）/ `comm_modify vel yes`（接触計算にゴースト粒子の速度が必…
- `types/dem/input.md:15` …デル依存 → 単粒子落下で e を校正（V6）。`damping tsuji` で `damp` を e として扱うかは要確認…
- `types/dem/input.md:16` …t` / `linear_nohistory x_gamma mu_t`。`mindlin_rescale` 等の派生は要確認…
- `types/dem/input.md:17` rolling / twisting / `rolling sds k_roll gamma_roll mu_roll`、`twisting marshall`（引数なし）/ `twisting sds k gamma mu`。引数順は要確認
- `types/dem/input.md:19` …Kt=NULL で Kn の 2/7 倍）。新規は `granular` 推奨。旧スタイルの存続はversion 依存・要確認…
- `types/dem/input.md:23` …0,v)` は run ごとに基準が戻るため、雛形は `step` から自前で作る）。STL メッシュ壁は標準では無い（要確認）…
- `types/dem/input.md:26` 粒子生成（連続投入） / `fix dep all deposit N type M seed region <ID> near <R> attempt <n> vz ...`。球の径・密度の指定は pour か `set` を使う（deposit 単独での指定は要確認）
- `types/dem/input.md:28` 接触力・配位 / `compute pair/local dist force ...` と `compute property/local patom1 patom2`（granular での対応可否と出力列は要確認）。LIGGGHTS の `compute pair/gran/local` の代替。配位数は `co…
- `types/dem/input.md:29` …compute_modify thermo_temp dynamic/dof yes`（旧 `dynamic yes`。要確認）。granular は弾性エネルギーを標準で出さない（要確認）→ KE 比の基準は `params.e_ref`…
- `types/dem/input.md:47` 接触ダンプ / `compute pair/gran/local` / `compute pair/local`（要確認）
- `types/dem/input.md:48` restart / `read_restart` 後に材料・壁・fix を再定義 / `read_restart` 後に `pair_style`/`pair_coeff`・壁・fix を再定義（pair の係数が restart に残るか・接触履歴は要確認）

## run.md

- `types/dem/run.md:21` ….dem.*` の STAGE=2 参照。LAMMPS で接触履歴が restart に残るかは version 依存・要確認）。載荷の継続は同じ載荷速度・同じ Δt で。…

## check.md

- `types/dem/check.md:17` …gh/--max-hertz`）と比較。列の並びと Hertz 比の定義は使用 versionの manual で確認（要確認）。…
- `types/dem/check.md:25` 剛性（E）スケーリング: E を 2 水準以上で QoI が不変。密充填の応力–ひずみ初期勾配は E 依存なので、準静的 QoI（強度・摩擦角・充填率）で評価。剛性数 κ = (E*/p)^(2/3)（`dem_numbers.py stiffness`）を併記し、剛体極限に十分近いか（閾値は文献依存・要確認）。
- `types/dem/check.md:44` …を判定（弾性エネルギーは自作 compute/変数が必要。LIGGGHTS/LAMMPS 標準 thermo には無い・要確認）。LAMMPS 雛形の KE 列は `c_kt`（`compute ke`）。…
- `types/dem/check.md:60` 同一設定・同一並列数の再実行（バイナリ一致を期待できるかは実装依存・要確認）。

## analyze.md

- `types/dem/analyze.md:21` ファブリック / 接触法線の異方性テンソル（要: 接触ダンプ。LIGGGHTS: `compute pair/gran/local`、LAMMPS: `compute pair/local` + `compute property/local`。granular で使えるか・出力列はversion 依存で要確認）

## scripts/

- `types/dem/scripts/dem_check.py:80` failure = sc.Failure("unknown", detail="終了マーカー/thermo が無いが原因ログなし。walltime 切れ・kill の可能性（要確認: pbs.log, qstat -x）",
- `types/dem/scripts/dem_check.py:130` failure = sc.Failure("numerical", "instability", f"Dangerous builds={v:g}: 近接リスト更新漏れ（要確認: neigh_modify の delay/every/check・skin、Δt）",
- `types/dem/scripts/dem_check.py:141` failure = sc.Failure("physical", "nonphysical", f"KE 比 {r:.3g} が閾値超過: 未平衡（安定化を延長して再確認。要確認）",
- `types/dem/scripts/dem_guard.py:84` msgs.append(f"{os.path.basename(f)}: create_box の type 数が変数（要確認）")
- `types/dem/scripts/dem_numbers.py:4` stiffness  剛性数 κ = (E*/p)^(2/3)（Hertz）、E* = E/(2(1-nu^2))（同材料）。要確認: 剛体極限の閾値は文献依存
- `types/dem/scripts/dem_triaxial.py:12` 注意: ダイレイタンシー角 ψ の換算は定義依存（要確認）。ここでは dε_v/dε_a のみ出す。

## templates/

- `types/dem/templates/in.dem.lammps:2` 実機未検証。構文はバージョン依存のものが多い（要確認 = 使用バージョンの doc で確認）。必要パッケージ: GRANULAR
- `types/dem/templates/in.dem.lammps:43` rolling sds <k_roll> <gamma_roll> <mu_roll>   twisting marshall       （要確認: 引数）
- `types/dem/templates/in.dem.lammps:86` 側方応力サーボ（三軸）。応力は box 体積基準で試料体積と異なる点に注意（要確認）
- `types/dem/templates/in.dem.lammps:91` 壁反力: fix wall/gran が力を出力するかは要確認。代替: 載荷面を凍結粒子層にして fix freeze の f_ID[3]
- `types/dem/templates/in.dem.liggghts:2` 実機未検証。構文・出力列は使用バージョンの manual で確認（要確認）。変数ブロックは LAMMPS 雛形 in.dem.lammps と同名。
- `types/dem/templates/in.dem.liggghts:85` variable fz equal f_lid[3]       # lid が受ける z 方向力（成分の並び要確認）
- `types/dem/templates/triaxial_yade.py:2` 注意: 実機未検証。API は YADE バージョン（yade --version）の docs で確認（要確認）。
- `types/dem/templates/triaxial_yade.py:47` s, e = triax.stress, triax.strain          # 応力は引張正の定義（符号は要確認）→ 圧縮正に直す

## thresholds.json

- `types/dem/thresholds.json:11` "source": "経験則・要調整（fix check/timestep/gran 第 2 値の定義は manual で要確認）",
