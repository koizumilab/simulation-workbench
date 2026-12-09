#!/usr/bin/env python3
"""熱流体の QoI 抽出（history）と無次元数・刻みの見積もり（numbers）。標準ライブラリのみ。

  history: 温度時系列（時刻, 温度）から融解時刻・液相線/固相線通過時刻・冷却速度・G・R を出す（CA 法 ExaCA の入力にもなる）
    uv run python scripts/cfd_thermal.py history T.csv --col T --liquidus 1700 --solidus 1600 [--tmin t]
        [--col2 T2 --dist d]            # 凝固方向に d だけ離れた 2 点目: R=d/Δt_liq, G=(T2(t_liq1)-T_liq)/d
        [--R 0.01 | --G 1e6]            # 片方が既知なら G·R = 冷却速度から他方を出す
        [--xyz X Y Z --exaca-out f.csv] # ExaCA 入力形式の 1 行を追記（列・単位は要確認: x,y,z,tm,tl,cr）
  numbers: 物性から Pr, Pe, Ra, Ste, Ma, Fo, Co, 熱境界層厚の目安。--dt --dx があれば Fo を V1.diffusion_number_max（/dim）で判定
    uv run python scripts/cfd_thermal.py numbers --rho --cp --k [--mu --U --L --beta --dT --g --Lf --dsigma_dT --dx --dt --dim]

単位は呼び出し側で揃える（SI 推奨: s, K, m）。温度は降温で液相線→固相線の順に通過する前提。

【共通化候補（CA 種別と重複）】次の純粋関数は入出力が数値列のみで、他モジュールに依存しない:
  crossings(t, T, level) -> list[(time, +1|-1)]
  thermal_history(t, T, t_liq_level, t_sol_level) -> dict
  gradient_and_speed(t, T1, T2, dist, liquidus) -> (G, R)
  g_r_from_rate(rate, R=None, G=None) -> (G, R)
"""
import argparse
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402
from cfd_common import series  # noqa: E402


# ---------- 純粋関数（共通化候補） ----------
def crossings(t, T, level):
    """T が level を横切る時刻（線形補間）と向き（+1: 昇温, -1: 降温）。(time, direction, segment_slope) のリスト。"""
    out = []
    for i in range(len(t) - 1):
        a, b = T[i] - level, T[i + 1] - level
        if a == b:
            continue
        if (a < 0 <= b) or (a > 0 >= b):
            s = (T[i + 1] - T[i]) / (t[i + 1] - t[i])
            out.append((t[i] + (level - T[i]) / s, 1 if b > a else -1, s))
    return out


def thermal_history(t, T, liquidus, solidus):
    """融解時刻 t_melt（最初の昇温での液相線通過）、ピーク後の最初の降温での液相線通過 t_liq と固相線通過 t_sol、
    冷却速度（t_liq 位置の区間勾配 cr_liq と、液相線→固相線の平均 cr_mean。いずれも K/s の正値）。無ければ None。"""
    ip = max(range(len(T)), key=lambda i: T[i])
    up = [c for c in crossings(t, T, liquidus) if c[1] > 0]
    dn_l = [c for c in crossings(t, T, liquidus) if c[1] < 0 and c[0] >= t[ip]]
    dn_s = [c for c in crossings(t, T, solidus) if c[1] < 0 and c[0] >= t[ip]]
    r = {"T_peak": T[ip], "t_peak": t[ip], "t_melt": up[0][0] if up else None,
         "t_liq": dn_l[0][0] if dn_l else None, "t_sol": dn_s[0][0] if dn_s else None,
         "cr_liq": -dn_l[0][2] if dn_l else None, "cr_mean": None, "t_solidification": None}
    if r["t_liq"] is not None and r["t_sol"] is not None and r["t_sol"] > r["t_liq"]:
        r["t_solidification"] = r["t_sol"] - r["t_liq"]
        r["cr_mean"] = (liquidus - solidus) / r["t_solidification"]
    return r


def gradient_and_speed(t, T1, T2, dist, liquidus):
    """凝固方向に dist 離れた 2 点（点 2 が後から凝固）から R=dist/(t_liq2-t_liq1)、G=(T2(t_liq1)-liquidus)/dist。"""
    c1 = [c for c in crossings(t, T1, liquidus) if c[1] < 0]
    c2 = [c for c in crossings(t, T2, liquidus) if c[1] < 0]
    if not c1 or not c2 or c2[0][0] <= c1[0][0]:
        return None, None
    t1 = c1[0][0]
    for i in range(len(t) - 1):               # T2(t1) を線形補間
        if t[i] <= t1 <= t[i + 1]:
            w = (t1 - t[i]) / (t[i + 1] - t[i])
            T2_at = T2[i] + w * (T2[i + 1] - T2[i])
            return (T2_at - liquidus) / dist, dist / (c2[0][0] - t1)
    return None, None


def g_r_from_rate(rate, R=None, G=None):
    """冷却速度 = G·R（局所で成り立つ関係）。R か G の片方から他方を返す。"""
    if R:
        return rate / R, R
    if G:
        return G, rate / G
    return None, None


# ---------- CLI ----------
def _fmt(v):
    return "n/a" if v is None else f"{v:.6g}"


def cmd_history(a):
    if not os.path.isfile(a.file):
        sc.bad_input(f"ファイルがない: {a.file}")
    t, T = series(a.file, a.col, a.tmin)
    if len(t) < 3:
        sc.bad_input("データ点が少なすぎます")
    if a.liquidus <= a.solidus:
        sc.bad_input("--liquidus は --solidus より大きい値")
    r = thermal_history(t, T, a.liquidus, a.solidus)
    G = R = None
    if a.col2:
        t2, T2 = series(a.file, a.col2, a.tmin)
        if len(t2) != len(t) or a.dist is None:
            sc.bad_input("--col2 には --dist が必要で、時刻列が --col と一致すること")
        G, R = gradient_and_speed(t, T, T2, a.dist, a.liquidus)
    elif r["cr_liq"] is not None and (a.R or a.G):
        G, R = g_r_from_rate(r["cr_liq"], a.R, a.G)
    for k, v in r.items():
        print(f"{k}: {_fmt(v)}")
    print(f"G: {_fmt(G)}")
    print(f"R: {_fmt(R)}")
    print(f"G_over_R: {_fmt(G / R if G and R else None)}")
    print(f"G_times_R: {_fmt(G * R if G and R else None)}")
    if r["t_liq"] is None:
        print("# 降温での液相線通過なし（未凝固、または液相線が範囲外）", file=sys.stderr)
    if a.xyz and a.exaca_out:
        if None in (r["t_melt"], r["t_liq"], r["cr_liq"]):
            sc.bad_input("t_melt/t_liq/cr_liq のいずれかが求まらず ExaCA 行を出せません")
        new = not os.path.exists(a.exaca_out)
        with open(a.exaca_out, "a") as f:
            if new:
                f.write("x,y,z,tm,tl,cr\n")
            f.write(f"{a.xyz[0]:g},{a.xyz[1]:g},{a.xyz[2]:g},{r['t_melt']:.8g},{r['t_liq']:.8g},{r['cr_liq']:.8g}\n")


def cmd_numbers(a):
    out = []
    alpha = a.k / (a.rho * a.cp)
    out.append(f"alpha={alpha:.6g} m2/s")
    nu = a.mu / a.rho if a.mu else None
    if nu:
        pr = a.mu * a.cp / a.k
        out.append(f"Pr={pr:.6g}")
        if a.U and a.L:
            re = a.rho * a.U * a.L / a.mu
            out.append(f"Re={re:.6g}")
            out.append(f"δ_T/L ~ Re^-1/2 Pr^-1/3 = {re ** -0.5 * pr ** (-1 / 3):.4g}（層流平板の目安・Pr ≳ 0.6）")
        if a.beta and a.dT and a.L:
            ra = a.g * a.beta * a.dT * a.L ** 3 / (nu * alpha)
            out.append(f"Ra={ra:.6g}  Gr={ra / pr:.6g}")
            out.append(f"δ_T/L ~ Ra^-1/4 = {ra ** -0.25:.4g}（自然対流の目安）")
        if a.dsigma_dT and a.dT and a.L:
            out.append(f"Ma={abs(a.dsigma_dT) * a.dT * a.L / (a.mu * alpha):.6g}")
    if a.U and a.L:
        out.append(f"Pe={a.U * a.L / alpha:.6g}")
    if a.Lf and a.dT:
        out.append(f"Ste={a.cp * a.dT / a.Lf:.6g}")
    verdicts = []
    if a.dx and a.dt:
        fo = alpha * a.dt / a.dx ** 2
        th = sc.load_thresholds(sc.locate(__file__, "thresholds.json"), None, a.threshold)
        lim = th["V1.diffusion_number_max"] / a.dim
        out.append(f"Fo=αΔt/Δx²={fo:.6g}（陽的な拡散の上限 {lim:g} = {th['V1.diffusion_number_max']:g}/dim）")
        if a.U:
            out.append(f"Co=UΔt/Δx={a.U * a.dt / a.dx:.6g}")
        ev = f"Fo={fo:.4g}, 上限 {lim:g}; " + th.fmt("V1.diffusion_number_max") + "（陽的に扱う場合のみ意味を持つ）"
        verdicts.append(sc.Verdict("V1", "pass" if fo <= lim else "fail", ev))
        fail = None if fo <= lim else sc.Failure("numerical", "instability", "拡散数が陽的安定限界を超過", ev)
        sys.exit(sc.emit(verdicts, failure=fail, comments=out))
    for o in out:
        print(f"# {o}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("history")
    h.add_argument("file")
    h.add_argument("--col", required=True)
    h.add_argument("--col2")
    h.add_argument("--dist", type=float)
    h.add_argument("--liquidus", type=float, required=True)
    h.add_argument("--solidus", type=float, required=True)
    h.add_argument("--R", type=float)
    h.add_argument("--G", type=float)
    h.add_argument("--tmin", type=float)
    h.add_argument("--xyz", type=float, nargs=3)
    h.add_argument("--exaca-out")
    n = sub.add_parser("numbers")
    for k in ("rho", "cp", "k"):
        n.add_argument(f"--{k}", type=float, required=True)
    for k in ("mu", "U", "L", "beta", "dT", "Lf", "dsigma_dT", "dx", "dt"):
        n.add_argument(f"--{k}", type=float)
    n.add_argument("--g", type=float, default=9.80665)
    n.add_argument("--dim", type=int, choices=(1, 2, 3), default=3)
    sc.add_threshold_args(n)
    a = ap.parse_args()
    (cmd_history if a.cmd == "history" else cmd_numbers)(a)


if __name__ == "__main__":
    main()
