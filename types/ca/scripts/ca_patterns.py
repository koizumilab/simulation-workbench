"""ca_check.py が使う ExaCA のログ文言・出力ファイルの既定（データ）。標準ライブラリのみ。

ExaCA の実ログ文言・出力ファイル名は確認できていない（要確認）。確認後は `ca_check.py --patterns FILE.json`
（下と同じキーの JSON。`rules` は置換、`rules_extra` は追加）で埋める。未設定のままだと V0 は
Exit_status と出力ファイルの有無だけで判定し、終了マーカーが無ければ evidence にその旨を書く。

キー:
  finished : 正常終了マーカーの正規表現のリスト（1 つ一致で終了。空 = 未設定）
  outputs  : 完全性を見る出力ファイルの glob のリスト（run_dir 相対。空 = 検査しない）。要確認
  log_globs: ログ候補（--log 未指定時に順に探す）。要確認
  rules    : [{regex, category, subcategory, detail, severity}]（severity: fail | warn）
"""
import copy

DEFAULT = {
    "finished": [],
    "outputs": [],
    "log_globs": ["log.exaca", "exaca.log", "*.log", "*.out", "*.o[0-9]*"],
    "rules": [
        {"regex": r"Segmentation fault|SIGSEGV", "category": "software", "subcategory": "crash",
         "detail": "セグメンテーション違反", "severity": "fail"},
        {"regex": r"MPI_ABORT|MPI_Abort", "category": "software", "subcategory": "mpi_abort",
         "detail": "MPI_ABORT（最初に落ちた rank のログを探す）", "severity": "fail"},
        {"regex": r"command not found|error while loading shared libraries", "category": "software",
         "subcategory": "missing_executable", "detail": "実行ファイル・共有ライブラリが見つからない", "severity": "fail"},
        {"regex": r"Kokkos::Impl::throw_runtime_exception|terminate called after throwing|std::bad_alloc",
         "category": "software", "subcategory": "other", "detail": "Kokkos/C++ 例外（GPU メモリ不足の可能性。要確認）",
         "severity": "fail"},
        {"regex": r"No such file or directory|[Cc]ould not open|[Cc]annot open", "category": "input",
         "subcategory": "missing_file", "detail": "入力・材料・方位・温度ファイルが開けない（要確認）", "severity": "fail"},
        {"regex": r"(?<![A-Za-z_])-?(nan|inf)(?![A-Za-z_])", "category": "numerical", "subcategory": "nan",
         "detail": "nan/inf（要確認: 出力の列名等の誤検出もあり得る）", "severity": "warn"},
    ],
}


def load(extra=None):
    d = copy.deepcopy(DEFAULT)
    if extra:
        for k, v in extra.items():
            if k == "rules_extra":
                d["rules"] += v
            else:
                d[k] = v
    return d
