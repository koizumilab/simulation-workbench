#!/bin/bash
#PBS -N {{name}}
#PBS -q {{queue}}
#PBS -l select={{select}}
#PBS -l walltime={{walltime}}
#PBS -j oe
#PBS -o runs/{{run}}/pbs.log
set -euo pipefail

RUN_DIR="$PBS_O_WORKDIR/runs/{{run}}"
mkdir -p "$RUN_DIR"
cd "$RUN_DIR"

export OMP_NUM_THREADS={{ompthreads}}
# module purge; module load <code>/<version>

echo "start $(date -Iseconds) host=$(hostname) jobid=$PBS_JOBID"
rc=0
# --- 実行コマンド（references/type/run.md）。失敗しても後続の記録を残すため `|| rc=$?` を付ける ---
# <実行コマンド> > run.log 2>&1 || rc=$?

echo "end $(date -Iseconds) rc=$rc"

# --- 任意: 簡易検証（既定は無効。使うときだけコメントを外す）-----------------------------
# 軽い存在確認だけをここに置く。判定（V0–V7）・種別スクリプトの呼び出しはジョブに入れず、
# 結果確認時（verify-results）に実行する（references/core/verification.md）。
# 結果は runs/<n>/quick_check.txt に書く。失敗してもジョブの終了コード（rc）は変えない。
# {
#   echo "rc=$rc"
#   grep -q '<終了マーカー>' run.log && echo "marker=ok" || echo "marker=missing"
#   for f in <必須出力ファイル>; do [ -s "$f" ] && echo "$f=ok" || echo "$f=missing"; done
# } > quick_check.txt 2>&1 || true
# ------------------------------------------------------------------------------------------

exit "$rc"
