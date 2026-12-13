"""ca_check.py が使う ExaCA のログ文言・出力ファイルの既定（データ）。標準ライブラリのみ。

文言は ExaCA 2.1.0 のソースで確認（出典は各項目。version 依存: 他 version は再確認）。出力ファイル名は入力の
`Printing.OutputFile` で決まるため既定は空。`ca_check.py --patterns FILE.json`（下と同じキーの JSON。
`rules` は置換、`rules_extra` は追加）で埋める。

キー:
  finished : 正常終了マーカーの正規表現のリスト（1 つ一致で終了。空 = 未設定）
  outputs  : 完全性を見る出力ファイルの glob のリスト（run_dir 相対。空 = 検査しない）。2.1.0 の名前:
             ログ `<PathToOutput><OutputFile>.json`（rank 0。src/CAinputs.hpp）、VTK `<OutputFile>[_layerN][_count].vtk`
             （src/CAprint.hpp）。例 `{"outputs": ["<OutputFile>.json", "<OutputFile>*.vtk"]}`。
             ExaCA は出力ファイルを開けたか確認しない（CAprint.hpp）ため、出力先不正は無出力で終わる → outputs を設定する
  log_globs: ログ候補（--log 未指定時に順に探す）。ExaCA の実行ログは stdout のみ（`log.exaca` は submit.sh のリダイレクト名）
  rules    : [{regex, category, subcategory, detail, severity}]（severity: fail | warn）
"""
import copy

DEFAULT = {
    # 2.1.0 src/CAtimers.hpp printFinal（rank 0 が終了時に stdout へ出力）。
    "finished": [r"Total time = "],
    "outputs": [],
    "log_globs": ["log.exaca", "exaca.log", "*.log", "*.out", "*.o[0-9]*"],
    "rules": [
        {"regex": r"Segmentation fault|SIGSEGV", "category": "software", "subcategory": "crash",
         "detail": "セグメンテーション違反", "severity": "fail"},
        {"regex": r"MPI_ABORT|MPI_Abort", "category": "software", "subcategory": "mpi_abort",
         "detail": "MPI_ABORT（最初に落ちた rank のログを探す）", "severity": "fail"},
        {"regex": r"command not found|error while loading shared libraries", "category": "software",
         "subcategory": "missing_executable", "detail": "実行ファイル・共有ライブラリが見つからない", "severity": "fail"},
        # 2.1.0: 入力検証は std::runtime_error("Error: ...")。main は catch せず terminate（what(): Error: ...）。
        # src/CAinputs.hpp, bin/run.cpp。「Error: Must provide path to input file」も同様。
        {"regex": r"(what\(\):\s*|^)Error: ", "category": "input", "subcategory": "parameter",
         "detail": "ExaCA の入力検証エラー（2.1.0 の `Error: ...`。例: Domain will not fully solidify、Conflicting substrate input）",
         "severity": "fail"},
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
