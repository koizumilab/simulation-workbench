#!/usr/bin/env python3
"""温度履歴の純粋計算（標準ライブラリのみ。入出力は数値列のみ、単位は呼び出し側で統一）。
cfd_thermal.py（熱流体の QoI 抽出）と ca_thermal.py（ExaCA 入力）が共用する。

  crossings(t, T, level) / thermal_history(t, T, liquidus, solidus) / gradient_and_speed(t, T1, T2, dist, liquidus)
  g_r_from_rate(rate, R, G) / gradient_rate(G, R) / cooling_rate_at(t, T, i)
  tip_undercooling(V, a, n) / hunt_g_crit(n0, dtn, dtc, phi)
"""
import math


def crossings(t, T, level):
    """T が level を横切る時刻（線形補間）。[(time, direction, segment_slope, i)]。
    direction: +1 昇温 / -1 降温、slope: 区間の dT/dt、i: 区間 [i, i+1] の始点インデックス。"""
    out = []
    for i in range(len(t) - 1):
        a, b = T[i] - level, T[i + 1] - level
        if a == b:
            continue
        if (a < 0 <= b) or (a > 0 >= b):
            s = (T[i + 1] - T[i]) / (t[i + 1] - t[i])
            out.append((t[i] + (level - T[i]) / s, 1 if b > a else -1, s, i))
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


def gradient_rate(G, R):
    """G [K/m], R [m/s] → (G*R [K/s] 冷却速度, G/R [K s/m^2])。R=0 のとき G/R は inf。"""
    return G * R, (G / R if R else math.inf)


def cooling_rate_at(t, T, i):
    """区間 [i-1,i] の冷却速度 -dT/dt [T単位/t単位]（正 = 冷却）。"""
    return -(T[i] - T[i - 1]) / (t[i] - t[i - 1])


def tip_undercooling(V, a, n):
    """先端過冷度 ΔTc = (a V)^(1/n)（べき乗近似。a, n は KGT 等へのフィットで合金ごと。要確認）。"""
    return (a * V) ** (1.0 / n)


_LN_051 = -math.log(1 - 0.49)


def hunt_g_crit(n0, dtn, dtc, phi=0.49):
    """Hunt の CET 臨界温度勾配 G_c = c(φ) N0^(1/3) [1-(ΔTn/ΔTc)^3] ΔTc  [K/m]（n0 [m^-3], 過冷度 [K]）。
    c(0.49)=0.617（完全等軸 G<G_c）。φ 依存は (-ln(1-φ))^(-1/3) で補外（φ=0.0066 で 2.9 前後＝完全柱状 G>G_c）。
    文献（Hunt 1984, Gäumann 2001）で要確認。ΔTc<=ΔTn は核生成が起きず G_c=0。"""
    if dtc <= dtn:
        return 0.0
    c = 0.617 * (_LN_051 / -math.log(1 - phi)) ** (1.0 / 3.0)
    return c * n0 ** (1.0 / 3.0) * (1 - (dtn / dtc) ** 3) * dtc
