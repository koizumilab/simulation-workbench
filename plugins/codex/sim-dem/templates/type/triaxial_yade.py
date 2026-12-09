# YADE 雛形: 周期境界の等方圧縮 → 排水三軸圧縮（PeriTriaxController）
# 注意: 実機未検証。API は YADE バージョン（yade --version）の docs で確認（要確認）。
# 実行: yade -j $OMP_NUM_THREADS -n -x triaxial_yade.py  （終了後 results.csv を dem_triaxial.py で解析。`--where stage=shear`）
from yade import pack, plot
import math, csv

# ---- パラメータ（job.yaml params と一致させる）
SEED = 1
N = 4000
RMEAN, RFUZZ = 1e-3, 0.3        # 半径平均・相対ばらつき
E, NU, RHO = 1e8, 0.25, 2500
FRIC_DEG = 30.0                 # 粒子間摩擦角 [deg]
P = 100e3                       # 拘束圧 [Pa]
EPS_RATE = 0.1                  # 軸ひずみ速度 [1/s]（I 数で準静的を確認して決める）
EPS_END = 0.2                   # 終端軸ひずみ
UNB_TOL = 1e-3                  # 不釣合力比の閾値（V5）

O.materials.append(FrictMat(young=E, poisson=NU, frictionAngle=math.radians(FRIC_DEG), density=RHO))

# 周期セルに雲状生成。体積は目標粒子数と半径から概算
L = (N * 4.0 / 3.0 * math.pi * RMEAN ** 3 / 0.55) ** (1.0 / 3.0)
sp = pack.SpherePack()
sp.makeCloud((0, 0, 0), (L, L, L), rMean=RMEAN, rRelFuzz=RFUZZ, periodic=True, seed=SEED)
O.periodic = True
O.cell.setBox(L, L, L)
sp.toSimulation()

triax = PeriTriaxController(label='triax', goal=(-P, -P, -P), stressMask=7,
                            globUpdate=5, maxStrainRate=(10., 10., 10.), maxUnbalanced=UNB_TOL,
                            relStressTol=1e-3, dynCell=True, doneHook='stage_done()')
O.engines = [
    ForceResetter(),
    InsertionSortCollider([Bo1_Sphere_Aabb()], verletDist=0.5 * RMEAN),
    InteractionLoop([Ig2_Sphere_Sphere_ScGeom()], [Ip2_FrictMat_FrictMat_FrictPhys()],
                    [Law2_ScGeom_FrictPhys_CundallStrack()]),
    GlobalStiffnessTimeStepper(timestepSafetyCoefficient=0.8),
    triax,
    NewtonIntegrator(damping=0.2),   # 局所減衰: 圧縮段のみ。動的問題は 0 を検討（V5）
    PyRunner(command='record()', iterPeriod=200),
]
rows = []
stage = ['compact']
base = [Vector3.Zero]   # せん断開始時のひずみ（ひずみを段ごとにゼロ基準へ）


def record():
    s, e = triax.stress, triax.strain          # 応力は引張正の定義（符号は要確認）→ 圧縮正に直す
    d = e - base[0]
    rows.append([stage[0], O.iter, -d[2], -s[2], -s[0], -(d[0] + d[1] + d[2]), unbalancedForce()])
    if stage[0] == 'shear' and -d[2] >= EPS_END:
        O.pause()


def stage_done():
    if stage[0] == 'compact':
        print('compaction done: porosity', utils.porosity(), 'unbalanced', unbalancedForce())
        stage[0] = 'shear'
        base[0] = triax.strain
        triax.stressMask = 3                    # x,y: 応力制御、z: ひずみ制御
        triax.goal = (-P, -P, base[0][2] - EPS_END)   # z は目標ひずみ（圧縮 = 負, log ひずみ）
        triax.maxStrainRate = (10., 10., EPS_RATE)
        triax.doneHook = ''


O.run()
O.wait()
with open('results.csv', 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['stage', 'iter', 'eps_a', 'sigma_1', 'sigma_3', 'eps_v', 'unbalanced'])
    w.writerows(rows)
