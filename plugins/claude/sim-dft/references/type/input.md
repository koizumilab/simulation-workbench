# DFT: input

## 構成（VASP 例）
- `INCAR`, `POSCAR`, `KPOINTS`（または KSPACING）, `POTCAR`（ライセンス上、リポジトリにコミットしない。生成手順と PP 名を記録）
- QE: `pw.in`（`&control/&system/&electrons/&ions/&cell`, `ATOMIC_SPECIES`, `K_POINTS`）+ UPF のパスと md5。

## 雛形（プラグインルート基準）
| 用途 | ファイル |
|---|---|
| VASP 基準 INCAR（収束試験・緩和・静的を兼ねる。モード別の差は冒頭の表と `[mode]` コメント） | `templates/type/INCAR` |
| QE 基準 pw.in（scf / relax / vc-relax。差は `[mode]` コメント） | `templates/type/pw.in` |
| Γ 中心メッシュ | `templates/type/KPOINTS.gamma` |
| submit.sh の実行コマンド部分 | `templates/type/submit.sh.run-example` |
- `{{...}}` を置換して使う。コメント行（`#`/`!`）は残してよい。
- **job は差分だけ**: 雛形（`templates/type/INCAR`・`pw.in`）から作り、job は `job.yaml: params` の差分（ENCUT、k 点、モードなど）だけを持つ。input は params から生成する（`simwb.py render` が使える。手でコピー・編集しない）。
- 複数 exp で使う PP（POTCAR/UPF）はパスとハッシュ（md5/sha256）を `system.pseudopotential.files` に書く。exp にコピーしない（POTCAR はコミットしない）。
- **version 依存の入力**: INCAR タグ（IVDW・LASPH・METAGGA 等）と QE の `input_dft`・vdW・occupations の指定は `system.code.version` で既定値・名前が変わり得る。雛形を使った version を job 記録に残し、version を変えたら input を再点検する（`plan.md`「version 依存」）。
- 点検は `scripts/dft_potcheck.py <runs/n>`（PP と入力の整合）。

## 生成
- pymatgen / ASE で構造・k 点を生成し、生成スクリプトを exp に残す。
- 多段（relax → scf → nscf）は段ごとにサブディレクトリ（`01-relax/`, `02-scf/`）を作り、前段の CONTCAR/CHGCAR を引き継ぐ手順を submit.sh に書く。
- 収束試験は vary 以外のファイルを全 job で完全に同一にする（基準 input から生成するので INCAR は vary の 1 行だけ異なる）。

## 点検表（dry-check）
| 項目 | 確認 |
|---|---|
| 構造 | 原子数・組成・格子定数・最近接距離（異常接近 < 0.7 Å なし）・空間群（spglib） |
| POTCAR | 元素順 = POSCAR の元素順。PP の version（POTCAR の TITEL 日付、QE は PP セット名と version）が system と一致。`grep -E 'TITEL|ENMAX' POTCAR` で確認（`dft_potcheck.py` が元素順・生成汎関数の混在・ENCUT を自動点検） |
| PP の妥当性 | 生成汎関数 = 計算汎関数。半内殻（_pv/_sv/_d）の選択が系に合う（plan.md「PP の選定」）。QE は UPF の element・pseudo_type・functional が ATOMIC_SPECIES と一致し、ecutwfc/ecutrho が PP 推奨（SSSP/UPF ヘッダ）以上。PP を変える比較は convergence/PP の種類 exp で保証 |
| ENCUT | depends_on の値と一致。PREC。最大 ENMAX 以上、セル緩和は × 1.3 以上（`V5.encut_enmax_factor*`）。QE は ecutwfc/ecutrho が PP 推奨以上 |
| k 点 | 密度が job 間で同一（Å⁻¹）。Γ 中心/MP（六方晶は Γ 中心）。異方セルは軸ごとに調整 |
| smearing | ISMEAR/SIGMA: 金属 1 or 2 (MP) σ≈0.1–0.2, 半導体/絶縁体 0 σ≤0.05, DOS は −5（四面体、k≥4）。緩和・力に −5 は不適（金属では MP/Gauss）。QE: occupations と degauss（Ry 単位） |
| スピン | ISPIN, MAGMOM（原子数と一致、未指定は既定値 1 μB/原子）、LSORBIT。QE: nspin, starting_magnetization(i) |
| 緩和 | IBRION, ISIF（固定セル=2 / 全緩和=3）, NSW, EDIFFG（力基準 −0.01〜−0.02 eV/Å）。QE: calculation, forc_conv_thr, etot_conv_thr, nstep |
| SCF | EDIFF（1e-6 程度、フォノン 1e-8）, NELM, ALGO, 混合（AMIX/BMIX、磁性系 AMIX_MAG）。QE: conv_thr, mixing_beta |
| +U, vdW | LDAU* と IVDW が system と一致。LDAUTYPE・LDAUL/U/J の元素順は POSCAR 順 |
| 出力 | LWAVE/LCHARG（後段で使うなら TRUE）、LORBIT。不要な WAVECAR は FALSE（容量） |
| 応力 | 応力を使う job は ISIF≥2（ISIF=0 は応力を計算しない）。QE は tstress=.true. |
| 力・応力のために | 力を使う job は EDIFF を厳しめ（1e-7 程度）。QE は tprnfor=.true. |
| job 間差分 | `diff` で vary 以外の差がない |
| 試験 | 小 k 点・NSW=1 で起動確認（PP 読み込み・メモリ） |
| 並列 | NCORE/KPAR と k 点数・ノード数の整合（k 点数が KPAR で割り切れる）。QE の `-nk` も同様 |
| 再開 | 継続 run は ISTART/ICHARG と WAVECAR/CHGCAR の有無が一致 |

## 元素の組み合わせによる点検（詳細は plan.md「元素の組み合わせで変わる計算条件」）
| 含まれる元素・系 | input で確認 |
|---|---|
| O, N, F, C, H | ENCUT が最大 ENMAX 以上（`dft_potcheck.py`）。全 job で同一 |
| 遷移金属酸化物・f 電子 | LDAU/LDAUTYPE/LDAUL/LDAUU/LDAUJ の元素順 = POSCAR 順。U 値の出典。U あり/なしの化合物を同じ式で比較していないか |
| Fe, Co, Ni, Mn, Cr | ISPIN=2、MAGMOM（原子数と一致）、FM/AFM の初期配置。QE は nspin と starting_magnetization(i) |
| 重元素 | SOC を使うなら LSORBIT/非コリニア ビルド（QE: noncolin, lspinorb と相対論 PP）。比較 job 間で統一 |
| 層状・分子系 | IVDW（11/12 等）が system.vdw と一致。全 job で統一 |
| 金属 + 絶縁体 混在 | ISMEAR/SIGMA（QE: occupations/degauss）を全 job・参照状態で統一 |
| 分子参照（O2 等） | 十分大きなボックス・スピン偏極・Γ 点のみ。補正の出典 |
