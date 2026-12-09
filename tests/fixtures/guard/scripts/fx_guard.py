#!/usr/bin/env python3
"""guard テスト用の判定スクリプト: fx_guard.py ok|fail|unknown|crash|echo [args...]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import simcheck as sc

mode = sys.argv[1]
if mode == "crash":
    raise SystemExit(7)
if mode == "echo":
    sys.exit(sc.guard_result(True, "args=" + "|".join(sys.argv[2:])))
sys.exit(sc.guard_result({"ok": True, "fail": False, "unknown": None}[mode], f"mode={mode}\n根拠行 {' '.join(sys.argv[2:])}"))
