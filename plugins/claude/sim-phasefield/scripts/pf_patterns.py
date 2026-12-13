"""pf_check.py が使うログ文言パターンの既定（コード別）。標準ライブラリのみ。

パターンはコードではなくデータ。上書きは `pf_check.py --patterns FILE.json`（FILE は下のキーを持つ JSON。
`rules` は丸ごと置換、`rules_extra` は追加）。コードの version でログ文言が変わったときもここ/JSON だけ直す。

キー:
  finished  : 正常終了マーカーの正規表現のリスト（1 つでも一致で終了とみなす。空 = 未設定）
  step      : 1 ステップの行。名前付きグループ t（時刻）と dt（時間刻み）、任意で n。None = 未設定
  nl        : 非線形反復の行。名前付きグループ it, res。None = 反復数を判定しない
  cutback   : 解の失敗・時間刻み縮小を示す行のリスト（回数を数える）
  abort     : 打切りを示す行のリスト（fail）
  diverged  : 発散の語（例 PETSc の DIVERGED_*）の正規表現。None = なし
  nan       : nan/inf の検出（全コード共通の汎用）。nan_line_filter があればその行だけ対象
  rules     : [{regex, category, subcategory, detail, severity}]  severity: fail | warn
              warn はコメントを出し、終了マーカーが無い場合の V0 を unknown にする（fail にはしない）
MICRESS の文言・既定は「要確認」: 実ログで確認して JSON で埋める（check.md の MICRESS 節の表）。
"""
import copy

_COMMON_RULES = [
    {"regex": r"Segmentation fault|SIGSEGV", "category": "software", "subcategory": "crash",
     "detail": "セグメンテーション違反", "severity": "fail"},
    {"regex": r"MPI_ABORT|MPI_Abort", "category": "software", "subcategory": "mpi_abort",
     "detail": "MPI_ABORT（最初に落ちた rank のログを探す）", "severity": "fail"},
    {"regex": r"command not found|error while loading shared libraries", "category": "software",
     "subcategory": "missing_executable", "detail": "実行ファイル・共有ライブラリが見つからない", "severity": "fail"},
    {"regex": r"No such file or directory", "category": "input", "subcategory": "missing_file",
     "detail": "ファイルが見つからない（入力・DB・restart のパス）", "severity": "fail"},
]

DEFAULTS = {
    "moose": {
        "finished": [r"Finished Executing"],
        "step": r"Time Step\s+(?P<n>\d+),\s*time\s*=\s*(?P<t>[^,\s]+),\s*dt\s*=\s*(?P<dt>\S+)",
        "nl": r"^\s*(?P<it>\d+)\s+Nonlinear\s+\|R\|\s*=\s*(?P<res>\S+)",
        "cutback": [r"Solve Did NOT Converge"],
        "abort": [r"Aborting as solve did not converge"],
        "diverged": r"DIVERGED_\w+",
        "nan": r"(?<![A-Za-z0-9_])[-+]?(nan|inf)(?![A-Za-z0-9_])",
        "nan_line_filter": r"\|R\|",
        "rules": _COMMON_RULES + [
            {"regex": r"\*\*\* ERROR \*\*\*", "category": "input", "subcategory": "parameter",
             "detail": "MOOSE の ERROR（要確認: 入力検証エラーが多いが実行時エラーのこともある）", "severity": "fail"},
        ],
    },
    "micress": {
        # 要確認: 以下の MICRESS 固有パターンは未検証の汎用推測。実ログで確認して --patterns で上書きする。
        "finished": [],        # 要確認: 正常終了を示す行（実ログから）
        "step": None,          # 要確認: 時刻と時間刻みが出るログ行（名前付きグループ t, dt）
        "nl": None,
        "cutback": [],         # 要確認: 時間刻み縮小・やり直しの行
        "abort": [],
        "diverged": None,
        "nan": r"(?<![A-Za-z0-9_])[-+]?(nan|inf(inity)?)(?![A-Za-z0-9_])",
        "nan_line_filter": None,
        "rules": _COMMON_RULES + [
            {"regex": r"(?i)(\bTQ\b|thermo-?calc).*(error|fail|cannot|unable)", "category": "input",
             "subcategory": "parameter", "severity": "warn",
             "detail": "熱力学 DB/TQ 呼び出し失敗（要確認: DB・元素・相・温度範囲の不整合は input、TQ 内部異常は software に付け替え）"},
            {"regex": r"(?i)licen[cs]e.*(fail|error|not (found|available)|unable|expired|denied)", "category": "resource",
             "subcategory": "license", "severity": "warn", "detail": "ライセンス取得失敗の疑い（要確認）"},
            {"regex": r"(?i)(linear\w*|range).*(out of|outside|exceed)|(out of|outside).*(linear\w*|range)", "category": "input",
             "subcategory": "parameter", "severity": "warn",
             "detail": "線形化範囲外の疑い（要確認: 温度・組成が線形化状態図の範囲外）"},
            {"regex": r"(?i)(^|\s)(fatal|error)\b", "category": "unknown", "subcategory": "", "severity": "warn",
             "detail": "error/fatal を含む行（要確認: 内容で分類）"},
        ],
    },
}


def get_patterns(code, override=None):
    """code の既定 + override（dict）をマージして返す。"""
    P = copy.deepcopy(DEFAULTS[code])
    for k, v in (override or {}).items():
        if k == "rules_extra":
            P["rules"] = P["rules"] + v
        elif not k.startswith("_"):
            P[k] = v
    return P
