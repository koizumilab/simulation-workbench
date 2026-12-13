#!/usr/bin/env python3
"""VASP / QE の run ディレクトリから V0/V1 を判定し、job.yaml の verification にそのまま貼れる YAML を出力する。

使い方: uv run python scripts/dft_check.py jobs/<job>/runs/<n> [--threshold V1.fmax=0.02] [--fmax 0.02] [--pmax 1.0] [--qe-out pw.out]
終了コード: 0=fail なし（unknown を含む）, 1=fail あり, 2=入力不正
fail 時は末尾に failure ブロック（job.yaml の runs[-1].failure に貼る）。層の順: scheduler/resource(pbs.log) → software → input → numerical。
"""
import argparse
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
import dft_common as C  # noqa: E402

# (正規表現, category, subcategory, 説明, action(空=既定), 確実か)。上から最初に一致したものを採用（原因に近いものを先に）。
VASP_RULES = [
    (r"command not found|error while loading shared libraries", "software", "missing_executable", "実行ファイル/共有ライブラリが見つからない", "", True),
    (r"ZBRENT: fatal error", "numerical", "nonconvergence", "ZBRENT: 線探索（イオン緩和）が失敗", "", True),
    (r"Error EDDDAV|Sub-Space-Matrix is not hermitian", "numerical", "instability", "対角化が不安定（EDDDAV）", "", True),
    (r"BRMIX: very serious problems", "numerical", "divergence", "電荷密度の混合が破綻（初期構造・対称性の疑い）", "", False),
    (r"VERY BAD NEWS|internal error in subroutine", "input", "parameter", "VASP 内部エラー（構造・対称性・入力値の不整合が多い）", "", False),
    (r"forrtl:|[Ss]egmentation fault", "software", "crash", "異常終了（Fortran ランタイムエラー/segfault）", "", False),
    (r"MPI_ABORT|mpirun noticed that process rank", "software", "mpi_abort", "MPI abort（最初に落ちた rank のログを確認）", "", True),
    (r"\bERROR\b", "software", "other", "VASP が ERROR を出力", "", False),
]
VASP_WARN = [
    r"distance between some ions is very small", r"highest band is occupied at some k-points",
    r"wrap around error", r"aliasing error", r"Reciprocal lattice and k-lattice belong to different class",
]
QE_RULES = [
    (r"command not found|error while loading shared libraries", "software", "missing_executable", "実行ファイル/共有ライブラリが見つからない", "", True),
    (r"Maximum CPU time exceeded", "resource", "timeout", "QE の max_seconds/walltime 到達", "extend", False),
    (r"too many bands are not converged|c_bands: .*eigenvalues not converged", "numerical", "nonconvergence", "対角化が収束しない", "", True),
    (r"S matrix not positive definite", "input", "parameter", "S 行列が正定値でない（QE user guide 5.0.0.7: 構造の誤り・PP 不良・対角化の失敗。原子位置と PP を確認、diagonalization='cg'）", "", True),
    (r"read_namelists|bad line in namelist", "input", "syntax", "入力 namelist の構文エラー（QE read_namelists の bad line in namelist）", "", True),
    (r"No such file|cannot open|file .* not found|error opening", "input", "missing_file", "ファイルが開けない", "", False),
    (r"[Ss]egmentation fault", "software", "crash", "segfault", "", True),
    (r"MPI_ABORT|mpirun noticed that process rank", "software", "mpi_abort", "MPI abort（最初に落ちた rank のログを確認）", "", True),
    (r"Error in routine|%{10,}", "software", "other", "QE が Error in routine を出力", "", False),
]
QE_WARN = [r"eigenvalues not converged", r"negative rho", r"Warning"]


def qe_error_message(path):
    """'Error in routine X (n):' とその次行（detail 補助）。"""
    try:
        lines = open(path, errors="replace").read().splitlines()
    except OSError:
        return ""
    for i, ln in enumerate(lines):
        if "Error in routine" in ln:
            return " ".join(x.strip() for x in lines[i:i + 2])
    return ""


def check_vasp(d, run_dir, th, pbs):
    logs = [os.path.join(run_dir, n) for n in ("OUTCAR", "vasp.out")] + sorted(glob.glob(os.path.join(run_dir, "*.err"))) \
        + [os.path.join(run_dir, "pbs.log")]
    warns = C.find_hits(logs, VASP_WARN)
    # ---- V0
    fail = None
    ev = []
    if pbs:
        fail = pbs
        ev.append("%s/%s: %s" % (pbs.category, pbs.subcategory, pbs.evidence))
    if not d["has_output"]:
        v0, v1, fail = C.v0_no_output("OUTCAR", ev, fail, logs, VASP_RULES, ("INCAR", "POSCAR", "POTCAR", "KPOINTS"), run_dir)
        return v0, v1, fail, warns, None
    if fail is None:
        fail = C.classify_app(logs, VASP_RULES)
        if fail:
            ev.append("%s/%s: %s" % (fail.category, fail.subcategory, fail.evidence))
    if not d["finished"]:
        ev.append("OUTCAR に 'General timing and accounting' なし（未完了/異常終了。このマーカーは VASP wiki に記載なし、出力末尾の慣習的な目印）")
        if fail is None:
            fail = sc.Failure("unknown", "", "終了マーカーが無い。原因不明（ログに原因の文字列が無い。qstat -xf・pbs.log で確認）",
                              "OUTCAR: 'General timing and accounting' なし", "report")
    vx = C.read(os.path.join(run_dir, "vasprun.xml"))
    if vx is not None and "</modeling>" not in vx:
        ev.append("vasprun.xml が閉じていない")
        if fail is None:
            fail = sc.Failure("unknown", "", "vasprun.xml が途中で切れている。原因不明（ログに原因の文字列が無い）", "vasprun.xml に </modeling> なし", "report")
    v0_ok = fail is None and d["finished"]
    if v0_ok:
        ev.append("OUTCAR: 'General timing and accounting' あり、エラー文字列なし")
    if warns:
        ev.append("警告: " + C.fmt_hits(warns))
    v0 = sc.Verdict("V0", "pass" if v0_ok else "fail", "; ".join(ev))
    # ---- V1
    ev, bad = [], []
    it = d["scf_iters"]
    nelm = d["nelm"] or 60  # NELM 既定 60（VASP wiki NELM、2026-12-12 確認）
    if d["n_ionic"] == 0:
        bad.append(("SCF 反復が OUTCAR に無い", ""))
    elif d["elec_unconv"] > 0:
        bad.append(("EDIFF 未達 %d ステップ（NELM=%d）" % (d["elec_unconv"], nelm), "OUTCAR: aborting loop EDIFF was not reached"))
    elif d["elec_reached"] < d["n_ionic"]:
        bad.append(("EDIFF 到達 %d/%d ステップ（打切り・未完了の疑い）" % (d["elec_reached"], d["n_ionic"]), ""))
    else:
        ev.append("全 %d イオンステップで EDIFF=%s 達成（SCF 反復 最大 %d / NELM=%d）" % (d["n_ionic"], d["ediff"], max(it), nelm))
        if "V1.scf_max_iter_ratio" in th and max(it) >= th["V1.scf_max_iter_ratio"] * nelm:
            ev.append("SCF 反復が NELM 近傍（%d/%d, %s）。混合設定を確認すること" % (max(it), nelm, th.fmt("V1.scf_max_iter_ratio")))
    relax = d["nsw"] not in (None, 0) and d["ibrion"] in (1, 2, 3)
    cell = relax and (d["isif"] or 0) >= 3
    if relax:
        if d["ionic_reached"]:
            ev.append("イオン緩和: reached required accuracy（%d ステップ, NSW=%d）" % (d["n_toten"], d["nsw"]))
        else:
            bad.append(("イオン緩和が未収束（'reached required accuracy' なし, NSW=%s）" % d["nsw"], "OUTCAR: 'reached required accuracy' なし"))
    C.force_stress(d, th, relax, cell, ev, bad)
    mh = d["mag_history"]
    if d["ispin"] == 2 and mh:
        ev.append("mag 初期→最終 %.3f→%.3f" % (mh[0], mh[-1]))
        if abs(mh[0]) > th.get("V1.mag_lost_initial_abs", 0.5) and abs(mh[-1]) < th.get("V1.mag_lost_final_abs", 0.05):
            ev.append("磁気モーメント消失の疑い（人が確認, %s）" % th.fmt("V1.mag_lost_initial_abs", "V1.mag_lost_final_abs"))
    v1, f1 = C.v1_result(ev, bad, "許容値・混合・NSW・初期構造の見直し")
    return v0, v1, (fail if not v0_ok else None), warns, f1


def check_qe(d, run_dir, th, pbs):
    out = d.get("output_path")
    logs = [p for p in (out, os.path.join(run_dir, "pbs.log")) if p] + sorted(glob.glob(os.path.join(run_dir, "*.err")))
    warns = C.find_hits(logs[:1], QE_WARN, 2)
    ev, fail = [], None
    if pbs:
        fail = pbs
        ev.append("%s/%s: %s" % (pbs.category, pbs.subcategory, pbs.evidence))
    if not d["has_output"]:
        v0, v1, fail = C.v0_no_output("pw 出力", ev, fail, logs, QE_RULES, ("pw*.in",), run_dir)
        return v0, v1, fail, warns, None
    if fail is None:
        fail = C.classify_app(logs, QE_RULES)
        if fail:
            msg = qe_error_message(out) if fail.evidence.startswith(os.path.basename(out)) else ""
            if msg:
                fail.detail += "。" + msg
            ev.append("%s/%s: %s" % (fail.category, fail.subcategory, fail.evidence))
    if not d["finished"]:
        ev.append("'JOB DONE.' なし")
        if fail is None:
            fail = sc.Failure("unknown", "", "JOB DONE が無い。原因不明（ログに原因の文字列が無い。qstat -xf・pbs.log で確認）",
                              "%s: 'JOB DONE.' なし" % os.path.basename(out), "report")
    v0_ok = fail is None and d["finished"]
    if v0_ok:
        ev.append("%s: 'JOB DONE.' あり、エラーなし" % os.path.basename(out))
    if warns:
        ev.append("警告: " + C.fmt_hits(warns))
    v0 = sc.Verdict("V0", "pass" if v0_ok else "fail", "; ".join(ev))
    ev, bad = [], []
    inp = d["inputs"]
    calc = inp.get("calculation", "")
    relax = calc in ("relax", "vc-relax") or (not calc and d["n_scf_done"] > 1 and (d["bfgs_converged"] or d["bfgs_maxsteps"]))
    cell = calc == "vc-relax"
    if d["scf_fail"] > 0:
        bad.append(("SCF 未収束 %d 回" % d["scf_fail"], "%s: convergence NOT achieved" % os.path.basename(out)))
    elif d["scf_ok"] == 0:
        bad.append(("'convergence has been achieved' なし", ""))
    else:
        ev.append("SCF 収束 %d 回（'!' %d 個）" % (d["scf_ok"], d["n_scf_done"]))
    if relax:
        if d["bfgs_converged"]:
            ev.append("bfgs converged")
        else:
            bad.append(("BFGS 未収束" + ("（最大ステップ到達）" if d["bfgs_maxsteps"] else "（bfgs failed）" if d["bfgs_failed"] else ""), ""))
    C.force_stress(d, th, relax, cell, ev, bad)
    if d["magmom_total"] is not None and "nspin" in inp and inp["nspin"] != "1":
        ev.append("total magnetization %.2f" % d["magmom_total"])
    v1, f1 = C.v1_result(ev, bad, "混合・許容値・nstep・初期構造の見直し")
    return v0, v1, (fail if not v0_ok else None), warns, f1


def check_run(run_dir, th, qe_out=None, pbs=None):
    """(v0, v1, failure, warns, d)。dft_conv.py からも呼ぶ。コード未検出なら (None, ..., d)。"""
    d = C.parse_run(run_dir, qe_out)
    if d["code"] == "vasp":
        r = check_vasp(d, run_dir, th, pbs)
    elif d["code"] == "qe":
        r = check_qe(d, run_dir, th, pbs)
    else:
        return None, None, None, [], d
    v0, v1, f0, warns, f1 = r
    return v0, v1, (f0 or f1), warns, d


def load_th(run_dir, overrides):
    return sc.load_thresholds(sc.locate(__file__, "thresholds.json"), sc.find_metadata(run_dir), overrides)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run_dir")
    sc.add_threshold_args(ap)
    ap.add_argument("--fmax", type=float, help="--threshold V1.fmax=... の別名 [eV/A]")
    ap.add_argument("--pmax", type=float, help="--threshold V1.pmax=... の別名 [kbar]")
    ap.add_argument("--qe-out", help="QE 出力ファイル名（既定: pw.out、なければ Program PWSCF を含む *.out/*.log）")
    a = ap.parse_args()
    if not os.path.isdir(a.run_dir):
        sc.bad_input("run_dir がない: %s" % a.run_dir)
    ov = list(a.threshold)
    if a.fmax is not None:
        ov.append("V1.fmax=%g" % a.fmax)
    if a.pmax is not None:
        ov.append("V1.pmax=%g" % a.pmax)
    th = load_th(a.run_dir, ov)
    pbs = sc.classify_pbs(a.run_dir)
    v0, v1, failure, warns, d = check_run(a.run_dir, th, a.qe_out, pbs)
    if v0 is None:
        sc.bad_input("VASP/QE の出力を検出できない: %s" % a.run_dir)
    vs = [v0, v1]
    if not any(v.verdict == "fail" for v in vs):
        failure = None
    # failure は最上流の層（V0 の failure を優先、無ければ V1）。fail が無ければ出さない
    return sc.emit(vs, failure, comments=["code=%s run=%s" % (d["code"], a.run_dir)])


if __name__ == "__main__":
    sys.exit(main())
