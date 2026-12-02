#!/usr/bin/env python3
"""Corre la suite unittest del repo y emite un resumen parseable por el gate.

Salida en caso verde:  Tests  <n> passed (<n>)  [<k> skipped]
Exit code = el de unittest (0 solo si todo pasa).
"""
import re
import subprocess
import sys

CMD = [sys.executable, "-m", "unittest", "discover", "tests"]


def main() -> int:
    proc = subprocess.run(CMD, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (proc.stdout or "") + (proc.stderr or "")
    ran = re.search(r"Ran (\d+) tests?", out)
    skipped = re.search(r"skipped=(\d+)", out)
    failures = re.search(r"failures=(\d+)", out)
    errors = re.search(r"errors=(\d+)", out)
    total = int(ran.group(1)) if ran else 0
    sk = int(skipped.group(1)) if skipped else 0
    fail = int(failures.group(1)) if failures else 0
    err = int(errors.group(1)) if errors else 0
    tail = "\n".join(out.strip().splitlines()[-25:])

    if proc.returncode == 0 and total > 0:
        print(f"Tests  {total} passed ({total})  skipped={sk}")
        return 0

    print(tail)
    print(f"Tests  {fail + err} failed ({total} total, {sk} skipped)")
    return proc.returncode or 1


if __name__ == "__main__":
    sys.exit(main())
