# 未確定事項: md

件数: 26
コード: LAMMPS, GROMACS, その他古典 MD/MLIP-MD

## setup.md

- `types/md/setup.md:3` 前提（研究室）: コードは **LAMMPS / GROMACS**（`overview.md` 参照）。GPU は NVIDIA のみ（型番混在）。**ビルド済みの有無は要確認**（無ければ下のビルド骨子）。
- `types/md/setup.md:8` 2. 使う力場・ポテンシャルの形式に必要なパッケージ（LAMMPS）が入っているか（`has` と力場の style を照合）。MLIP-MD は追加パッケージ・外部ライブラリが要る（要確認）。
- `types/md/setup.md:11` ビルド手順（OSS・骨子。未ビルドの場合のみ。要確認: version・オプション名）
- `types/md/setup.md:27` LAMMPS / MPI / GPU または KOKKOS パッケージ（`-sf gpu` / `-k on g N -sf kk`。要確認）
- `types/md/setup.md:28` GROMACS / `gmx_mpi mdrun` / `gpu_support: CUDA` のビルドで `-nb gpu` 等（要確認）

## plan.md

- `types/md/plan.md:15` **LAMMPS**: コマンド・style 名・キーワード（`fix`・`pair_style`・`kspace_modify`・thermo の `econserve` など）、パッケージの有無、`units` ごとの既定値は version で変わり得る（要確認: 使用 version のマニュアル）。ログの文言…
- `types/md/plan.md:54` ReaxFF / パラメータセットが対象元素を含むこと。セットの想定系（水系・燃焼・酸化物など）と目的の系が合うかは出典で確認 / 元素の包含は同上。適用性は要確認（出典）
- `types/md/plan.md:57` H を含む / 拘束なし 0.5–1 fs、H 結合拘束で 2 fs。水素質量再配分でさらに大きい Δt は可能な場合があるが要確認 / `md.constraint.hydrogen_dt`
- `types/md/plan.md:60` 軽元素（H・Li など）の低温物性 / 核の量子効果が無視できない場合がある（古典 MD の適用範囲を確認。要確認） / design で明記

## check.md

- `types/md/check.md:37` …Eng, Volume, Density, c_mom[1..3] など。GROMACS の xvg は列名が異なるため要確認）。…
- `types/md/check.md:62` …tions`・`max force evaluations`・`linesearch alpha is zero` 等は要確認（機械精度で止まっただけの場合は力の最大値で判断）。…
- `types/md/check.md:67` 保存量: NVE が使えない系（熱浴付き本計算）は GROMACS `Conserved-En.`（`gmx energy`）・LAMMPS `econserve`（thermo キーワード、version により要確認）の時系列でドリフトを見る。
- `types/md/check.md:122` pbs.log にメモリ超過・`Cgroup mem limit exceeded` / mem 指定不足・系が大きい / resource / memory / fix-resources / mem を増やす（`Killed` のみは要確認）
- `types/md/check.md:127` `Neighbor list overflow`（LAMMPS、自動・要確認） / `neigh_modify one` 不足・過密 / input / parameter / fix-input / `neigh_modify one/page`↑、重なりを確認
- `types/md/check.md:144` seed 間で大きく異なる / 準安定状態のトラップ / physical / nonphysical（要確認） / redesign / 試行数増、増強サンプリング、初期構造の多様化

## scripts/

- `types/md/scripts/md_check.py:105` res.cand("unknown", "", "終了マーカーなし。異常終了か打切り（要確認: pbs.log・ログ末尾）", 0, "`Total wall time` なし", "report")
- `types/md/scripts/md_check.py:110` res.cand("unknown", "", "分類できない LAMMPS エラー（要確認）", ln, line)
- `types/md/scripts/md_check.py:122` res.cand("unknown", "", "最終 Step が目標未達。timer timeout・walltime 打切りなら extend（要確認: pbs.log と照合）",
- `types/md/scripts/md_check.py:133` res.fail1(f"最小化停止理由 '{crit}'（要確認: 収束とみなせない）")
- `types/md/scripts/md_check.py:166` res.cand("unknown", "", "終了マーカーなし。異常終了か打切り（要確認: pbs.log・ログ末尾）", 0, "`Finished mdrun` なし", "report")
- `types/md/scripts/md_check.py:172` res.cand("unknown", "", "分類できない GROMACS 致命的エラー（要確認）", ln, line)
- `types/md/scripts/md_check.py:192` res.fail1("EM: machine precision で停止、要求 Fmax 未達（要確認）")
- `types/md/scripts/md_check.py:194` res.cand("numerical", "nonconvergence", "EM が machine precision で停止（要求 Fmax 未達。要確認）", ln, line)

## templates/

- `types/md/templates/gromacs/md.mdp:7` …nergy=100。verlet-buffer-tolerance=-1 で rlist/nstlist を明示するかは要確認: version による）…
- `types/md/templates/lammps/in.run.lmp:33` econserve = etotal + 熱浴/圧力浴の累積エネルギー（保存量）。使用 version で未対応なら削除（要確認）

## thresholds.json

- `types/md/thresholds.json:78` "source": "経験則・要調整（要確認: 系・単位系のスケールに依存。MD が丸め誤差でドリフトする程度）",
