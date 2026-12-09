"""CA 種別スクリプトの共有ヘルパー（標準ライブラリのみ・simcheck/simwb と重複しない部分だけ）。

下の純粋関数群は CFD の cfd_thermal.py・Phase Field の粒径統計と共通化できる（外部依存なし、単位は呼び出し側で統一）:
  [温度] gradient_rate(G, R) / crossings(t, T, level) / cooling_rate_at(t, T, i) /
         hunt_g_crit(n0, dtn, dtc, phi) / tip_undercooling(V, a, n)
  [粒]   read_grid(path, layout, shape, cell) / grain_moments(dims, data, exclude) /
         eig_sym(m) / equiv_diameter(count, ndim) / summarize(values)
"""
import math
import re
import statistics

# ---------- 温度（純粋関数） ----------
def gradient_rate(G, R):
    """G [K/m], R [m/s] → (G*R [K/s] 冷却速度, G/R [K s/m^2])。R=0 のとき G/R は inf。"""
    return G * R, (G / R if R else math.inf)


def crossings(t, T, level):
    """T(t) が level を横切る点。[(t_cross, 'up'|'down', i)]（i は区間 [i-1,i]）。線形補間。t は昇順。"""
    out = []
    for i in range(1, len(t)):
        a, b = T[i - 1], T[i]
        if a < level <= b:
            kind = "up"
        elif a >= level > b:
            kind = "down"
        else:
            continue
        f = (level - a) / (b - a)
        out.append((t[i - 1] + f * (t[i] - t[i - 1]), kind, i))
    return out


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


# ---------- 粒（純粋関数） ----------
def _nums(line):
    return [x for x in re.split(r"[,\s]+", line.strip()) if x]


def read_grid(path, layout="grid2d", shape=None, cell=None):
    """粒 ID 配列を読む → (dims(nx,ny,nz), 平坦リスト x 最速)。
    layout: grid2d（行=y, 列=x）/ flat（shape=nx ny nz, x 最速）/ points（列 x y z id。座標は cell で割ってセル番号に）。
    '#' 始まり・数値でない行（ヘッダ）は無視。"""
    rows = []
    with open(path, errors="replace") as f:
        for line in f:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            try:
                rows.append([float(x) for x in _nums(line)])
            except ValueError:
                continue
    if layout == "grid2d":
        ny, nx = len(rows), max(len(r) for r in rows)
        if any(len(r) != nx for r in rows):
            raise ValueError("grid2d: 行ごとの列数が不揃い")
        return (nx, ny, 1), [int(v) for r in rows for v in r]
    if layout == "flat":
        flat = [int(v) for r in rows for v in r]
        if not shape or len(shape) != 3:
            raise ValueError("flat: --shape nx ny nz が必要")
        if len(flat) != shape[0] * shape[1] * shape[2]:
            raise ValueError(f"flat: 要素数 {len(flat)} != {shape[0]}*{shape[1]}*{shape[2]}")
        return tuple(shape), flat
    if layout == "points":
        h = cell or 1.0
        pts = [(round(r[0] / h), round(r[1] / h), round(r[2] / h), int(r[3])) for r in rows if len(r) >= 4]
        lo = [min(p[k] for p in pts) for k in range(3)]
        hi = [max(p[k] for p in pts) for k in range(3)]
        dims = tuple(hi[k] - lo[k] + 1 for k in range(3))
        data = [None] * (dims[0] * dims[1] * dims[2])
        for x, y, z, g in pts:
            data[(x - lo[0]) + dims[0] * ((y - lo[1]) + dims[1] * (z - lo[2]))] = g
        if any(v is None for v in data):
            raise ValueError("points: 格子に欠けがある（点数が nx*ny*nz に満たない）")
        return dims, data
    raise ValueError(f"layout 不明: {layout}")


def eig_sym(m):
    """対称 3x3（または 2x2 を 3x3 に埋めたもの）の固有値（昇順）。解析解（三角法）。"""
    a11, a12, a13, a22, a23, a33 = m[0][0], m[0][1], m[0][2], m[1][1], m[1][2], m[2][2]
    p1 = a12 ** 2 + a13 ** 2 + a23 ** 2
    if p1 == 0:
        return sorted([a11, a22, a33])
    q = (a11 + a22 + a33) / 3
    p2 = (a11 - q) ** 2 + (a22 - q) ** 2 + (a33 - q) ** 2 + 2 * p1
    p = math.sqrt(p2 / 6)
    b = [[(a11 - q) / p, a12 / p, a13 / p], [a12 / p, (a22 - q) / p, a23 / p], [a13 / p, a23 / p, (a33 - q) / p]]
    det = (b[0][0] * (b[1][1] * b[2][2] - b[1][2] * b[2][1]) - b[0][1] * (b[1][0] * b[2][2] - b[1][2] * b[2][0])
           + b[0][2] * (b[1][0] * b[2][1] - b[1][1] * b[2][0]))
    r = max(-1.0, min(1.0, det / 2))
    phi = math.acos(r) / 3
    e1 = q + 2 * p * math.cos(phi)
    e3 = q + 2 * p * math.cos(phi + 2 * math.pi / 3)
    return sorted([e3, 3 * q - e1 - e3, e1])


def grain_moments(dims, data, exclude=(0,)):
    """粒ごとの {id: {n, bbox, ar}}。ar = sqrt(λmax/λmin)（セル自身の 1/12 を加えた共分散の固有値。2D は 2 軸のみ）。"""
    nx, ny, nz = dims
    acc = {}
    for k, g in enumerate(data):
        if g in exclude:
            continue
        x, rem = k % nx, k // nx
        y, z = rem % ny, rem // ny
        s = acc.get(g)
        if s is None:
            s = acc[g] = [0, [0.0] * 3, [[0.0] * 3 for _ in range(3)], [nx, ny, nz], [-1, -1, -1]]
        s[0] += 1
        v = (x, y, z)
        for i in range(3):
            s[1][i] += v[i]
            s[3][i] = min(s[3][i], v[i])
            s[4][i] = max(s[4][i], v[i])
            for j in range(i, 3):
                s[2][i][j] += v[i] * v[j]
    out = {}
    nd = 2 if nz == 1 else 3
    for g, (n, sm, sq, lo, hi) in acc.items():
        c = [[sq[i][j] / n - (sm[i] / n) * (sm[j] / n) + (1 / 12 if i == j else 0) for j in range(3)] for i in range(3)]
        for i in range(3):
            for j in range(i):
                c[i][j] = c[j][i]
        if nd == 2:
            c[2] = [0, 0, 1.0]
            c[0][2] = c[1][2] = c[2][0] = c[2][1] = 0.0
            ev = sorted(eig_sym([[c[0][0], c[0][1], 0], [c[1][0], c[1][1], 0], [0, 0, 0]]))[1:]
        else:
            ev = eig_sym(c)
        out[g] = {"n": n, "bbox": (lo, hi), "ar": math.sqrt(ev[-1] / ev[0]) if ev[0] > 0 else math.inf}
    return out


def equiv_diameter(count, ndim):
    """セル数 → 等価円/球直径（セル単位）。2D: 2√(A/π)、3D: (6V/π)^(1/3)。"""
    return 2 * math.sqrt(count / math.pi) if ndim == 2 else (6 * count / math.pi) ** (1 / 3)


_T975 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262}


def summarize(x):
    """平均・標準偏差・SE・95% 区間半幅（n>=2、t は df<=9 の表、以降 2.0）。"""
    n = len(x)
    m = statistics.fmean(x)
    if n < 2:
        return {"n": n, "mean": m, "sd": None, "se": None, "ci95": None}
    sd = statistics.stdev(x)
    se = sd / math.sqrt(n)
    return {"n": n, "mean": m, "sd": sd, "se": se, "ci95": _T975.get(n - 1, 2.0) * se}
