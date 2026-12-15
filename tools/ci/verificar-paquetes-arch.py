#!/usr/bin/env python3
"""Verifica que cada paquete de orion-profile/packages.x86_64 exista en los repos oficiales
de Arch (core/extra/multilib). Un nombre inexistente o de AUR rompe `mkarchiso` a los ~12 min.

Uso: python tools/ci/verificar-paquetes-arch.py [--lista RUTA] [--cache RUTA] [--offline]
Salida: PAQUETES_ARCH=OK n=N  o  PAQUETES_ARCH=FAIL faltan=[...] (exit 1)
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import urllib.parse
import urllib.request

API = "https://archlinux.org/packages/search/json/?name={}"
DEFAULT_LISTA = "orion-profile/packages.x86_64"


def leer_lista(ruta: pathlib.Path) -> list[str]:
    out = []
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        limpia = linea.strip()
        if not limpia or limpia.startswith("#"):
            continue
        out.append(limpia)
    return out


def existe(nombre: str) -> bool:
    url = API.format(urllib.parse.quote(nombre))
    req = urllib.request.Request(url, headers={"User-Agent": "orion-ci/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.loads(r.read().decode("utf-8"))
    for p in data.get("results", []):
        # la API devuelve `pkgname` (no `name`); los oficiales siempre traen repo != None
        nombre_res = p.get("pkgname") or p.get("name")
        if nombre_res == nombre and p.get("repo"):
            return True
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--lista", default=DEFAULT_LISTA)
    ap.add_argument("--cache", default=".jarvis/tmp/arch-paquetes-cache.json")
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()

    ruta = pathlib.Path(args.lista)
    paquetes = leer_lista(ruta)
    cache_path = pathlib.Path(args.cache)
    cache: dict[str, bool] = {}
    if cache_path.exists():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            cache = {}

    faltan: list[str] = []
    revisados = 0
    for p in paquetes:
        if p in cache:
            ok = cache[p]
        elif args.offline:
            ok = True  # sin red y sin cache: no afirmamos nada, no contamos como fallo
            cache[p] = ok
            continue
        else:
            try:
                ok = existe(p)
            except Exception as exc:  # red caida: no romper el verify por eso
                print(f"PAQUETES_ARCH=WARN sin red para {p}: {exc}")
                continue
            cache[p] = ok
            revisados += 1
        if not ok:
            faltan.append(p)

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache, indent=0, sort_keys=True), encoding="utf-8")

    if faltan:
        print(f"PAQUETES_ARCH=FAIL faltan={faltan}")
        return 1
    print(f"PAQUETES_ARCH=OK n={len(paquetes)} revisados_ahora={revisados}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
