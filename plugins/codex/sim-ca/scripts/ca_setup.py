#!/usr/bin/env python3
"""simsetup.py の CA（Kokkos + ExaCA）固有 step。直接実行はせず simsetup.py が読み込む。

`steps(info, args)` が step（name, kind=build|smoke|note, description, script, needs_approval）を返す。
手順は `references/type/setup.md`（ExaCA 公式 README）に従う。
- ExaCA・Kokkos の version は `--exaca-version`・`--kokkos-version` で明示指定（未指定は推測せず exit 2）。
- GPU は info["gpu"]["detected_here"] と info["ca"]["kokkos_arch_candidates"] から型番（arch）ごとに生成。
  GPU が検出されなければ CPU（OpenMP）ビルドのみ。
- 値が不明な項目は `<要設定>`（スクリプトは未設定のままだと実行前に止まる）。setup.md の「要確認」は引き継ぐ。
"""
import re
import shlex
import sys

PLACEHOLDER = "<要設定>"


def add_arguments(ap):
    ap.add_argument("--exaca-version", help="ExaCA の git タグまたはブランチ（必須。推測しない。hash 指定は未対応: git clone --branch は hash を受け付けない）")
    ap.add_argument("--kokkos-version", help="Kokkos の git タグまたはブランチ（必須。hash 指定は未対応。ExaCA は 4.0 以上、setup.md）")


def _safe(v):
    return re.sub(r"[^A-Za-z0-9._-]", "_", v)


VERSION_RE = re.compile(r"^[A-Za-z0-9._/][A-Za-z0-9._/-]*$")  # 先頭 - は不可（git のオプション注入）
ARCH_RE = re.compile(r"^[A-Za-z0-9_]+$")


HEAD = f"""#!/usr/bin/env bash
# 生成: simsetup.py run（ca_setup.py）。内容を確認してから実行する。
set -euo pipefail
PREFIX="${{PREFIX:-{{prefix}}}}"
MODULES="${{MODULES:-{PLACEHOLDER}}}"   # module load の順序つき一覧（例: cmake gcc cuda openmpi。クラスタ依存）
case "$PREFIX$MODULES" in *'{PLACEHOLDER}'*) echo "PREFIX / MODULES が未設定（{PLACEHOLDER}）。環境変数で渡すか編集する" >&2; exit 2;; esac
# 非対話 bash では module が未定義のクラスタがある。初期化スクリプトの場所はクラスタ依存（要確認）
if ! command -v module >/dev/null 2>&1; then
  if [ -r /etc/profile.d/modules.sh ]; then set +u; . /etc/profile.d/modules.sh; set -u; fi
fi
command -v module >/dev/null 2>&1 || echo "警告: module コマンドが無い。module load は失敗し得る（要確認: module の初期化スクリプトの場所）" >&2
# shellcheck disable=SC2086
module load $MODULES
SRC="$PREFIX/src"
mkdir -p "$SRC"
"""


def _fetch(network):
    if network:
        return """fetch() {  # fetch <url> <ref> <dir>
  [ -d "$3" ] || git clone --branch "$2" "$1" "$3"
}
"""
    return """fetch() {  # ネットに出られない: ソースを事前に配置しておく（git clone はしない）
  [ -d "$3" ] || { echo "$3 が無い。ネット到達不可のため事前に配置する（$1 の $2）" >&2; exit 2; }
}
"""


def build_script(kind, arch, a, network):
    """kind: gpu | omp。"""
    kv, ev = a.kokkos_version, a.exaca_version
    tag = arch.lower() if kind == "gpu" else "omp"
    if kind == "gpu":
        kflags = f"-D Kokkos_ENABLE_CUDA=ON -D Kokkos_ARCH_{arch}=ON"
        note = (f"# GPU ビルド: Kokkos_ARCH_{arch}（compute capability から。型番ごとに別 install）。\n"
                "# 要確認: CUDA ビルドで ExaCA 側に Kokkos の nvcc_wrapper を CMAKE_CXX_COMPILER に指定する必要があるか（Kokkos の version による）。\n"
                "# 要確認: GPU-aware MPI（クラスタの MPI が CUDA 対応か。ompi_info --parsable --all | grep mpi_built_with_cuda_support）。\n")
    else:
        kflags = "-D Kokkos_ENABLE_OPENMP=ON -D Kokkos_ARCH_NATIVE=ON"
        note = "# CPU ビルド: OpenMP。要確認: ホスト arch（NATIVE はビルドしたノードの CPU。計算ノードと違うなら明示の Kokkos_ARCH_*）。\n"
    body = f"""{note}{_fetch(network)}KOKKOS_PREFIX="$PREFIX/kokkos-{tag}"
EXACA_PREFIX="$PREFIX/exaca-{tag}"
fetch https://github.com/kokkos/kokkos.git {shlex.quote(kv)} "$SRC/kokkos-{_safe(kv)}"
fetch https://github.com/LLNL/ExaCA.git {shlex.quote(ev)} "$SRC/ExaCA-{_safe(ev)}"
cd "$SRC/kokkos-{_safe(kv)}"
cmake -B build-{tag} -D CMAKE_BUILD_TYPE=Release -D CMAKE_INSTALL_PREFIX="$KOKKOS_PREFIX" {kflags}
cmake --build build-{tag} -j && cmake --install build-{tag}
cd "$SRC/ExaCA-{_safe(ev)}"
# nlohmann/json は ExaCA が自動取得する。ネット不可なら外部ビルドして CMAKE_PREFIX_PATH に追加（setup.md）
cmake -B build-{tag} -D CMAKE_BUILD_TYPE=Release -D CMAKE_PREFIX_PATH="$KOKKOS_PREFIX" -D CMAKE_INSTALL_PREFIX="$EXACA_PREFIX"
cmake --build build-{tag} -j && cmake --install build-{tag}
echo "installed: $EXACA_PREFIX/bin/ExaCA（要確認: 実行ファイルの位置は ExaCA の version で変わり得る）"
"""
    return HEAD.replace("{prefix}", PLACEHOLDER) + body


def smoke_script(kind, arch, a):
    tag = arch.lower() if kind == "gpu" else "omp"
    ev = _safe(a.exaca_version)
    gpu = ":ngpus=1" if kind == "gpu" else ""
    sel = f"select=1:ncpus=$NCPUS:mpiprocs=1{gpu}"
    return HEAD.replace("{prefix}", PLACEHOLDER) + f"""# smoke test: examples/Inp_DirSolidification.json を PBS で 1 job 流す（exp 外。pbs_guard の対象外）。
# 要確認: 入力が参照する相対パス・出力先（ExaCA の example の仕様）。QUEUE・NCPUS は <要設定>。
QUEUE="${{QUEUE:-{PLACEHOLDER}}}"
NCPUS="${{NCPUS:-{PLACEHOLDER}}}"
case "$QUEUE$NCPUS" in *'{PLACEHOLDER}'*) echo "QUEUE / NCPUS が未設定（{PLACEHOLDER}）。型番 {arch if kind == 'gpu' else 'CPU'} のノードを指す queue / 資源を環境変数で指定" >&2; exit 2;; esac
WORK="$PREFIX/smoke-{tag}"
mkdir -p "$WORK"
cat > "$WORK/submit.sh" <<EOF
#!/bin/bash
#PBS -N smoke-{tag}
#PBS -q $QUEUE
#PBS -l {sel}
#PBS -l walltime=00:10:00
module load $MODULES
cd "\\${{PBS_O_WORKDIR:-$WORK}}"
mpiexec -n 1 "$PREFIX/exaca-{tag}/bin/ExaCA" "$SRC/ExaCA-{ev}/examples/Inp_DirSolidification.json"
EOF
if grep -q '{PLACEHOLDER}' "$WORK/submit.sh"; then echo "$WORK/submit.sh に {PLACEHOLDER} が残っている。投入しない" >&2; exit 2; fi
cd "$WORK"
qsub submit.sh
echo "投入した。正常終了・出力・resources_used を確認し environment.yaml の smoke_test に記録する"
"""


def steps(info, args):
    if not args.exaca_version or not args.kokkos_version:
        missing = [n for n, v in (("--exaca-version", args.exaca_version), ("--kokkos-version", args.kokkos_version)) if not v]
        print(f"version を指定してください: {' '.join(missing)}（ExaCA・Kokkos の version は未決定のため推測しない）", file=sys.stderr)
        sys.exit(2)
    for n, v in (("--exaca-version", args.exaca_version), ("--kokkos-version", args.kokkos_version)):
        if not VERSION_RE.match(v):
            print(f"{n} の値が不正: {v!r}（git タグ/ブランチ名のみ。使える文字 A-Za-z0-9._/-、先頭 - 不可）", file=sys.stderr)
            sys.exit(2)
    out = []
    network = (info.get("network") or {}).get("github") is True
    if not network:
        out.append({"name": "network", "kind": "note", "needs_approval": False, "script": "",
                    "description": "github に到達できない。git clone を前提にせず、Kokkos・ExaCA（と nlohmann/json）のソースを事前に配置する"})
    det = info.get("gpu", {}).get("detected_here")
    cands = [str(x) for x in (info.get("ca", {}).get("kokkos_arch_candidates") or [])]
    archs = [x for x in cands if ARCH_RE.match(x)]  # スクリプトに埋め込むので識別子のみ
    unknown = [x for x in cands if x not in archs]
    if not isinstance(det, list) or not det or not archs:
        out.append({"name": "gpu-not-detected", "kind": "note", "needs_approval": False, "script": "",
                    "description": "GPU を検出できない（またはログインノード）。CPU ビルドのみ生成。GPU ビルドは GPU ノードで再実行（qsub -I 等）"})
    for x in unknown:
        out.append({"name": f"arch-{_safe(x)}", "kind": "note", "needs_approval": False, "script": "",
                    "description": f"{x}: Kokkos_ARCH_* の対応が無い。setup.md の表と使う Kokkos の version で確認（要確認）"})
    for arch in archs:
        out.append({"name": f"build-{arch.lower()}", "kind": "build", "needs_approval": True,
                    "description": f"Kokkos(CUDA, {arch}) → ExaCA をビルド・install（$PREFIX/kokkos-{arch.lower()}, exaca-{arch.lower()}）",
                    "script": build_script("gpu", arch, args, network)})
        out.append({"name": f"smoke-{arch.lower()}", "kind": "smoke", "needs_approval": True,
                    "description": f"{arch}: Inp_DirSolidification.json を PBS で 1 job 投入（queue・資源は {PLACEHOLDER}）",
                    "script": smoke_script("gpu", arch, args)})
    out.append({"name": "build-omp", "kind": "build", "needs_approval": True,
                "description": "Kokkos(OpenMP) → ExaCA（CPU ビルド）をビルド・install（$PREFIX/kokkos-omp, exaca-omp）",
                "script": build_script("omp", "", args, network)})
    out.append({"name": "smoke-omp", "kind": "smoke", "needs_approval": True,
                "description": "CPU ビルド: Inp_DirSolidification.json を PBS で 1 job 投入",
                "script": smoke_script("omp", "", args)})
    return out
