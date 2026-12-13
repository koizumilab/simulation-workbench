"""cfd_check.py が使うログ文字列パターン（コード別）。コードに埋め込まず、ここと外部指定で差し替える。

OpenFOAM / Fluent: 既存の確認済みパターン。
FLOW-3D: **全て要確認**（version・設定でファイル名・メッセージ文言が異なる）。実ファイルで確認して埋める。
  上書き（優先順位が高い順）: CLI `--pattern KEY=REGEX`（繰り返し可。そのキーの既定を置換）
                           > `--patterns-file FILE.json`（{"flow3d": {...}} または {...} = flow3d のみ）> 下の既定

FLOW3D のキー:
  log_globs          run_dir 内の既定ログ名（glob）。要確認（TODO: 実際のメッセージ/サマリーファイル名）
  complete           正常終了マーカー（正規表現のリスト）。空 = 未確認 → V0 は終了を確認できず unknown
  fatal              異常終了（V0 fail → software/other）
  nan                NaN/Inf の出現（numerical/nan）
  step_line          1 ステップ行。名前付きグループ (?P<cycle>) (?P<time>) (?P<dt>) が必須（文字列。空 = 時間刻み解析なし）
  pressure_nonconv   圧力反復の非収束メッセージ（numerical/nonconvergence）
  dt_limit           {名前: 正規表現}。dt を制限した要因（安定性限界など）の行。内訳の表示用（判定しない）
  warning            警告行（件数の表示のみ）
"""
import json
import re

FLOW3D = {
    "log_globs": ["hd3msg*"],          # TODO 要確認
    "complete": [],                     # TODO 要確認: 正常終了時に出る行
    "fatal": [r"(?i)\bfatal error\b", r"(?i)segmentation fault", r"(?i)floating point exception",
              r"MPI_ABORT was invoked"],  # 汎用。FLOW-3D 固有の文言は TODO 要確認
    "nan": [r"(?<![A-Za-z])(?:NaN|[-+]?Inf(?:inity)?)(?![A-Za-z])"],   # 汎用
    "step_line": "",                    # TODO 要確認
    "pressure_nonconv": [],             # TODO 要確認
    "dt_limit": {},                     # TODO 要確認
    "warning": [r"(?i)^\s*warning\b"],  # 汎用
}
LIST_KEYS = ("log_globs", "complete", "fatal", "nan", "pressure_nonconv", "warning")


def _check(d):
    for k in LIST_KEYS:
        d[k] = [d[k]] if isinstance(d[k], str) else list(d[k])
    pats = [r for k in LIST_KEYS if k != "log_globs" for r in d[k]] + list(d["dt_limit"].values())
    if d["step_line"]:
        pats.append(d["step_line"])
    for p in pats:
        re.compile(p)                    # 不正な正規表現は re.error
    if d["step_line"]:
        g = re.compile(d["step_line"]).groupindex
        if not {"cycle", "time", "dt"} <= set(g):
            raise ValueError("step_line には名前付きグループ cycle, time, dt が必要")
    return d


def flow3d_patterns(patterns_file=None, cli=()):
    """既定 < ファイル < CLI の順で合成。不正なら ValueError/re.error/OSError。"""
    d = json.loads(json.dumps(FLOW3D))
    if patterns_file:
        with open(patterns_file) as f:
            j = json.load(f)
        d.update({k: v for k, v in (j.get("flow3d", j)).items() if k in d})
    replaced = set()
    for item in cli:
        key, sep, val = item.partition("=")
        key = key.strip()
        if not sep:
            raise ValueError(f"--pattern は KEY=REGEX 形式: {item}")
        if key.startswith("dt_limit."):
            d["dt_limit"][key.split(".", 1)[1]] = val
        elif key == "step_line":
            d["step_line"] = val
        elif key in LIST_KEYS:
            if key not in replaced:
                d[key], _ = [], replaced.add(key)
            d[key].append(val)
        else:
            raise ValueError(f"未知のパターンキー: {key}")
    return _check(d)
