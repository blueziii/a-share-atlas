# -*- coding: utf-8 -*-
"""回归测试（纯本地，不联网）。用法：python tests/run_tests.py [关键字]"""
from __future__ import annotations

import importlib
import os
import sys
import time
import traceback
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)


def main(keyword: str = "") -> int:
    mods = sorted(f[:-3] for f in os.listdir(HERE)
                  if f.startswith("test_") and f.endswith(".py"))
    if keyword:
        mods = [m for m in mods if keyword in m]
    passed = failed = skipped = 0
    fails = []
    t00 = time.time()
    for m in mods:
        try:
            mod = importlib.import_module(m)
        except Exception:
            print(f"[导入失败] {m}")
            traceback.print_exc()
            failed += 1
            continue
        for name in sorted(dir(mod)):
            if not name.startswith("test_"):
                continue
            fn = getattr(mod, name)
            if not callable(fn):
                continue
            t0 = time.time()
            try:
                fn()
                print(f"  PASS {m}.{name}  ({time.time() - t0:.1f}s)")
                passed += 1
            except unittest.SkipTest as e:
                print(f"  SKIP {m}.{name}: {e}")
                skipped += 1
            except Exception as e:  # noqa: BLE001
                print(f"  FAIL {m}.{name}: {e}")
                traceback.print_exc()
                failed += 1
                fails.append(f"{m}.{name}")
    print("=" * 56)
    if skipped:
        print(f"通过 {passed} / 跳过 {skipped} / 失败 {failed}，用时 {time.time() - t00:.0f}s")
    else:
        print(f"通过 {passed} / 失败 {failed}，用时 {time.time() - t00:.0f}s")
    if fails:
        print("失败的：", ", ".join(fails))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else ""))
