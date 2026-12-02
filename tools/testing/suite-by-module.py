"""ORION OS - corre la suite por modulo con timeout, para aislar cuelgues.

Uso: python .jarvis/scripts/suite-by-module.py [timeout_segundos]

Imprime una linea por modulo (OK / FAIL / TIMEOUT) y el total. Sale con 0 solo
si todos los modulos terminaron OK o con skips.
"""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TIMEOUT = int(sys.argv[1]) if len(sys.argv) > 1 else 120


def modules():
    found = sorted(p.stem for p in (ROOT / "tests" / "unit").glob("test_*.py"))
    return ["tests.unit." + name for name in found]


def main() -> int:
    total = 0
    failures = []
    for module in modules():
        try:
            proc = subprocess.run(
                [sys.executable, "-m", "unittest", module],
                cwd=ROOT,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            print("%-40s TIMEOUT (>%ds)" % (module, TIMEOUT))
            failures.append(module)
            continue

        out = proc.stdout or ""
        ran = re.search(r"Ran (\d+) tests?", out)
        count = int(ran.group(1)) if ran else 0
        total += count
        if proc.returncode == 0:
            print("%-40s OK (%d)" % (module, count))
        else:
            print("%-40s FAIL (%d)" % (module, count))
            for line in out.splitlines():
                if line.startswith(("FAIL:", "ERROR:")):
                    print("    " + line.rstrip())
            failures.append(module)

    print("TOTAL_TESTS=%d" % total)
    print("MODULOS_FALLIDOS=%d" % len(failures))
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
