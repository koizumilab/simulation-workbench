#!/usr/bin/env python3
"""実行環境の調査（読み取りのみ・標準ライブラリのみ）。environment.yaml の素材を YAML で stdout に出す。

    python3 scripts/simenv.py [--build-dir DIR ...] [--prefix DIR ...]

- 全コマンドに timeout。取れない項目は `unknown`（推測しない）。ログインノードでは GPU が見えないことがあるので、
  GPU の調査は GPU ノード（qsub -I など）でも実行する。
- 種別固有の調査は同ディレクトリの `*_env.py` の `probe(info, args)` が `info` に追記する（種別ごとに 1 つ）。
- 出力は stdout のみ。environment.yaml への反映は人の承認後（setup-environment）。
"""
import argparse
import glob
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys

TIMEOUT = 15
TOOLS = [("cmake", "--version"), ("gcc", "--version"), ("g++", "--version"), ("nvcc", "--version"),
         ("mpirun", "--version"), ("mpiexec", "--version"), ("git", "--version"), ("uv", "--version"),
         ("python3", "--version"), ("qsub", "--version")]
MODULE_PATTERN = r"cmake|gcc|gnu|cuda|nvhpc|openmpi|mpich|mvapich|hpcx|kokkos|spack|python|json"
UNKNOWN = "unknown"


def run(cmd, shell=False, timeout=TIMEOUT):
    """(stdout+stderr, returncode)。実行できなければ (None, None)。"""
    try:
        p = subprocess.run(cmd, shell=shell, capture_output=True, text=True, timeout=timeout)
        return (p.stdout + p.stderr).strip(), p.returncode
    except (OSError, subprocess.TimeoutExpired):
        return None, None


def first_line(s):
    return s.splitlines()[0].strip() if s else UNKNOWN


def tool_info(name, flag):
    path = shutil.which(name)
    if not path:
        return None
    out, rc = run([path, flag])
    return {"path": path, "version": first_line(out) if rc == 0 else UNKNOWN}


def survey_host():
    mem = UNKNOWN
    try:
        with open("/proc/meminfo") as f:
            mem = round(int(re.search(r"MemTotal:\s+(\d+)", f.read()).group(1)) / 1024 / 1024, 1)
    except (OSError, AttributeError):
        pass
    return {"node": platform.node(), "os": platform.platform(), "cpu_count": os.cpu_count() or UNKNOWN, "mem_gb": mem}


def parse_pbsnodes(text):
    """pbsnodes -a の出力 → {資源キー: 値の集合(最大 12)} と node 数。"""
    res, n = {}, 0
    for line in text.splitlines():
        if line and not line[0].isspace() and "=" not in line:
            n += 1
        m = re.match(r"\s+(resources_available\.\S+|queue|state)\s*=\s*(.+)", line)
        if m:
            vals = res.setdefault(m.group(1), [])
            if m.group(2).strip() not in vals and len(vals) < 12:
                vals.append(m.group(2).strip())
    return {"nodes": n, "resources_available": res}


def survey_scheduler():
    if not shutil.which("qstat"):
        return {"type": UNKNOWN, "note": "qstat が無い（ログインノードで実行したか確認）"}
    out_q, _ = run(["qstat", "-Q"])
    out_n, _ = run(["pbsnodes", "-a"])
    d = {"type": "openpbs", "queues_raw": out_q.splitlines()[:40] if out_q else UNKNOWN}
    d.update(parse_pbsnodes(out_n) if out_n else {"nodes": UNKNOWN})
    return d


def survey_modules(pattern=MODULE_PATTERN):
    out, _ = run(["bash", "-lc", "module avail 2>&1"], timeout=60)
    if not out:
        return {"available": UNKNOWN, "note": "module コマンドが使えない"}
    names = sorted({t for t in re.split(r"\s+", out) if re.search(pattern, t, re.I) and "/" in t})
    return {"available": names[:80]}


def parse_gpu_csv(text):
    gpus = []
    for line in text.splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) >= 4:
            gpus.append({"model": p[0], "compute_cap": p[1], "memory_mib": p[2].replace("MiB", "").strip(), "driver": p[3]})
    return gpus


def survey_gpu():
    if not shutil.which("nvidia-smi"):
        return {"detected_here": [], "note": "nvidia-smi が無い。GPU ノードで再実行して確認（ログインノードに GPU が無いだけの可能性）"}
    out, rc = run(["nvidia-smi", "--query-gpu=name,compute_cap,memory.total,driver_version", "--format=csv,noheader"])
    return {"detected_here": parse_gpu_csv(out) if rc == 0 and out else UNKNOWN}


def survey_mpi():
    out, _ = run(["bash", "-lc", "ompi_info --parsable --all 2>/dev/null | grep mpi_built_with_cuda_support:value"])
    m = re.search(r"value:(\w+)", out or "")
    return {"cuda_aware": m.group(1) if m else UNKNOWN}


def reachable(host="github.com", port=443):
    try:
        socket.create_connection((host, port), timeout=3).close()
        return True
    except OSError:
        return False


def survey(args):
    info = {"host": survey_host(), "scheduler": survey_scheduler(), "modules": survey_modules(),
            "tools": {n: tool_info(n, f) or "not found" for n, f in TOOLS},
            "gpu": survey_gpu(), "mpi": survey_mpi(), "network": {"github": reachable()}}
    here = os.path.dirname(os.path.abspath(__file__))
    for f in sorted(glob.glob(os.path.join(here, "*_env.py"))):  # この plugin の種別固有 probe
        sys.path.insert(0, here)
        mod = __import__(os.path.basename(f)[:-3])
        mod.probe(info, args)
    return info


def dump(v, ind=0):
    """最小の YAML 出力（文字列は JSON 引用で安全に）。"""
    sp = "  " * ind
    if isinstance(v, dict):
        if not v:
            return "{}"
        return "\n".join(f"{sp}{k}:" + (" " + dump(x, 0) if _flat(x) else "\n" + dump(x, ind + 1)) for k, x in v.items())
    if isinstance(v, list):
        if not v:
            return "[]"
        return "\n".join(f"{sp}- " + (dump(x, 0) if _flat(x) else "\n" + dump(x, ind + 1)) for x in v)
    return json.dumps(v, ensure_ascii=False) if not isinstance(v, bool) else str(v).lower()


def _flat(x):
    return not isinstance(x, (dict, list)) or x == {} or x == []


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--build-dir", action="append", default=[], help="CMakeCache.txt を持つビルドディレクトリ（種別 probe が読む）")
    ap.add_argument("--prefix", action="append", default=[], help="install prefix（bin/ 以下の実行ファイルを種別 probe が探す）")
    print(dump(survey(ap.parse_args())))


if __name__ == "__main__":
    main()
