"""fem_*.py 共有ヘルパー（種別内の重複を集約。判定・閾値・YAML 出力そのものは simcheck を使う）。"""
import csv
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc  # noqa: E402


def thresholds(script_file, run_dir=None, overrides=None):
    """thresholds.json < metadata.yaml（run_dir から探索）< --threshold。"""
    md = sc.find_metadata(run_dir) if run_dir else None
    return sc.load_thresholds(sc.locate(script_file, "thresholds.json"), md, overrides)


def load_columns(path):
    """CSV/空白区切りの表 → {列名(大文字, 単位括弧除去): [float]}。履歴出力の CSV 化ファイル用。"""
    if not os.path.isfile(path):
        sc.bad_input(f"CSV がない: {path}")
    with open(path, newline="") as f:
        text = f.read()
    if not text.strip():
        sc.bad_input(f"CSV が空: {path}")
    comma = "," in text.splitlines()[0]
    lines = [l for l in text.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    rows = [next(csv.reader([l])) if comma else l.split() for l in lines]
    head = [re.split(r"[\s:\[\(]", h.strip())[0].upper() for h in rows[0]]
    cols = {h: [] for h in head}
    for r in rows[1:]:
        if len(r) < len(head):
            continue
        for h, v in zip(head, r):
            try:
                cols[h].append(float(v))
            except ValueError:
                pass
    return cols


def read_yaml(path):
    """YAML を dict で返す。PyYAML が無い/ファイルが無い/壊れていれば入力不正（exit 2）。"""
    if not path or not os.path.isfile(path):
        sc.bad_input(f"ファイルがない: {path}")
    try:
        d = sc.load_yaml(path) if hasattr(sc, "load_yaml") else sc._load_yaml(path)  # 統合担当が load_yaml のみに置換
    except Exception as e:  # noqa: BLE001
        sc.bad_input(f"{path} を読めない: {e}")
    if d is None:
        sc.bad_input("PyYAML が必要（この判定は入れ子の YAML を読む）")
    return d


def exp_files(path):
    """job_dir（jobs/<job>）または exp_dir を受け取り (metadata.yaml, job.yaml|None) を返す。"""
    path = os.path.abspath(path)
    if not os.path.isdir(path):
        sc.bad_input(f"ディレクトリがない: {path}")
    if os.path.isfile(os.path.join(path, "metadata.yaml")):
        return os.path.join(path, "metadata.yaml"), None
    md = os.path.normpath(os.path.join(path, "..", "..", "metadata.yaml"))
    job = os.path.join(path, "job.yaml")
    return md, (job if os.path.isfile(job) else None)
