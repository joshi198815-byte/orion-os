#!/usr/bin/env python3
"""Valida el ledger de los 13 pendientes (docs/roadmap/pendientes.json).

Regla dura del repo: un pendiente no se cierra por haberlo escrito en un doc.
Este validador exige que cada item `closed` tenga comando, resultado literal y
evidencia que exista en el arbol. Cada item `blocked` tiene que tener blocker no
vacio y un `closer` cuyos scripts existan: si un script se borra, el pendiente
deja de ser "cerrable" y el validador falla.

Uso:
    python tools/ci/pendientes.py            # valida, exit 1 si hay errores
    python tools/ci/pendientes.py --report   # tabla markdown
    python tools/ci/pendientes.py --json     # resumen json
    python tools/ci/pendientes.py --strict-closed  # exit 2 si queda algo bloqueado
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / "docs" / "roadmap" / "pendientes.json"
DOC = ROOT / "docs" / "roadmap" / "CIERRE-PENDIENTES-2026-12-11.md"
EXPECTED_ITEMS = 13
STATUSES = {"closed", "blocked"}
REQUIRED = ("id", "task", "title", "status", "command")
PATH_RE = re.compile(r"\b((?:tools|docs|desktop|tests|platform)/[A-Za-z0-9_./-]+\.(?:sh|py|qml|json|md|txt))")


def load(path: Path = LEDGER) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


FAIL_MARKERS = re.compile(r"\b(FALLA|FAILED|FAIL|ERROR)\b")
# Un informe que se autodescribe como fallido no puede cerrar un pendiente aunque
# traiga un `STAGE=OK` intermedio (caso real: la sonda T4 imprime STAGE=OK y
# luego T4_VERDICT=REVISAR).
NEGATIVE_VERDICT_MARKERS = re.compile(
    r"(?:_VERDICT|VERDICT|RESULTADO)\s*=\s*(REVISAR|FAIL|FALLA|NO|KO|MISSING|DOWN)\b"
)
# Marcas de OK FUERTES: el `OK` suelto ya no alcanza, porque cualquier paso
# intermedio imprime `OK` y el veredicto final puede ser otro.
OK_MARKERS = re.compile(
    r"\b(RESULTADO=OK|VERDICT=PASS|_VERDICT=PASS|T4_VERDICT=AUDIO_OK|BUILD_DONE_OK|_ACTIVITY=SI|SELF_TEST_FALLOS=0)\b"
)


def _resolve(rel: str) -> Path:
    path = Path(rel)
    return path if path.is_absolute() else ROOT / path


def _exists(rel: str) -> bool:
    return _resolve(rel).is_file()


def validate(ledger: dict, expect_items: int = EXPECTED_ITEMS) -> list[str]:
    errors: list[str] = []
    items = ledger.get("items") or []
    if len(items) != expect_items:
        errors.append(f"esperaba {expect_items} pendientes, encontre {len(items)}")

    seen: set[str] = set()
    for item in items:
        ident = str(item.get("id", "?"))
        for field in REQUIRED:
            if not str(item.get(field) or "").strip():
                errors.append(f"{ident}: falta campo obligatorio '{field}'")
        if ident in seen:
            errors.append(f"{ident}: id duplicado")
        seen.add(ident)

        status = item.get("status")
        if status not in STATUSES:
            errors.append(f"{ident}: status invalido {status!r}")
            continue

        if status == "closed":
            if not str(item.get("result") or "").strip():
                errors.append(f"{ident}: cerrado sin resultado literal medido")
            evidence = item.get("evidence") or []
            if not evidence:
                errors.append(f"{ident}: cerrado sin evidencia")
            for rel in evidence:
                if not _exists(rel):
                    errors.append(f"{ident}: evidencia inexistente -> {rel}")
            if item.get("closer"):
                errors.append(f"{ident}: cerrado pero todavia declara 'closer'")
            if item.get("blocker"):
                errors.append(f"{ident}: cerrado pero todavia declara 'blocker'")
        else:
            if not str(item.get("blocker") or "").strip():
                errors.append(f"{ident}: bloqueado sin motivo (blocker)")
            closer = item.get("closer") or []
            if not closer:
                errors.append(f"{ident}: bloqueado sin comando 'closer'")
            for rel in closer:
                if not _exists(rel):
                    errors.append(f"{ident}: closer inexistente -> {rel}")
            if item.get("evidence"):
                errors.append(f"{ident}: bloqueado pero declara evidencia (inventada)")

    return errors


def doc_path_errors(doc: Path = DOC) -> list[str]:
    """Todo path del doc de cierre tiene que existir: evita citar scripts fantasma."""
    if not doc.is_file():
        return [f"doc de cierre inexistente -> {doc.relative_to(ROOT)}"]
    errors = []
    for match in PATH_RE.finditer(doc.read_text(encoding="utf-8")):
        rel = match.group(1).rstrip(".,;)")
        if not _exists(rel):
            errors.append(f"{doc.name}: cita un path que no existe -> {rel}")
    return errors


def summarize(ledger: dict) -> dict:
    items = ledger.get("items") or []
    closed = [i["id"] for i in items if i.get("status") == "closed"]
    blocked = [i["id"] for i in items if i.get("status") == "blocked"]
    return {
        "total": len(items),
        "closed": len(closed),
        "blocked": len(blocked),
        "closed_ids": closed,
        "blocked_ids": blocked,
    }


def ingest(ledger_path: Path, ident: str, evidence: str, result: str | None = None,
           strict_markers: bool = True) -> str:
    """Cierra un pendiente SOLO con evidencia real en disco. Devuelve el resultado fijado."""
    path = Path(ledger_path)
    ledger = load(path)
    item = next((i for i in ledger.get("items") or [] if i.get("id") == ident), None)
    if item is None:
        raise SystemExit(f"ERROR {ident}: no existe en el ledger")
    if item.get("status") == "closed":
        raise SystemExit(f"ERROR {ident}: ya estaba cerrado")

    ev = _resolve(evidence)
    if not ev.is_file():
        raise SystemExit(f"ERROR {ident}: evidencia inexistente -> {evidence}")
    text = ev.read_text(encoding="utf-8", errors="replace").strip()
    if not text:
        raise SystemExit(f"ERROR {ident}: evidencia vacia -> {evidence}")
    upper = text.upper()
    if strict_markers and FAIL_MARKERS.search(upper):
        raise SystemExit(f"ERROR {ident}: la evidencia contiene un fallo -> {evidence}")
    if strict_markers and NEGATIVE_VERDICT_MARKERS.search(upper):
        raise SystemExit(
            f"ERROR {ident}: la evidencia se declara fallida (veredicto negativo) -> {evidence}"
        )
    if not OK_MARKERS.search(upper):
        raise SystemExit(f"ERROR {ident}: la evidencia no tiene marca de OK -> {evidence}")

    fijado = (result or next(
        (line.strip() for line in text.splitlines() if "OK" in line.upper() or "PASS" in line.upper()),
        "evidencia registrada",
    ))[:200]
    item["status"] = "closed"
    item["result"] = fijado
    item["evidence"] = [evidence]
    item.pop("blocker", None)
    item.pop("closer", None)
    path.write_text(json.dumps(ledger, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return fijado


def report(ledger: dict) -> str:
    lines = ["| id | tarea | pendiente | estado | respaldo |", "|---|---|---|---|---|"]
    for item in ledger.get("items") or []:
        respaldo = item.get("result") if item.get("status") == "closed" else item.get("blocker", "")
        respaldo = (respaldo or "").replace("|", "/")
        lines.append(
            f"| {item['id']} | {item['task']} | {item['title']} | {item['status']} | {respaldo} |"
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Valida el ledger de pendientes")
    parser.add_argument("--ledger", default=str(LEDGER))
    parser.add_argument("--doc", default=str(DOC))
    parser.add_argument("--report", action="store_true", help="tabla markdown")
    parser.add_argument("--json", action="store_true", help="resumen json")
    parser.add_argument("--strict-closed", action="store_true", help="exit 2 si queda algo bloqueado")
    parser.add_argument("--no-doc-check", action="store_true")
    parser.add_argument("--ingest", metavar="ID", help="cerrar un pendiente con evidencia real")
    parser.add_argument("--evidence", help="archivo de evidencia para --ingest")
    parser.add_argument("--result", help="resultado literal a fijar (si se omite se infiere)")
    parser.add_argument("--allow-fail-markers", action="store_true",
                        help="aceptar evidencia con lineas ERROR (logs del guest)")
    args = parser.parse_args(argv)

    if args.ingest:
        if not args.evidence:
            parser.error("--ingest requiere --evidence")
        fijado = ingest(Path(args.ledger), args.ingest, args.evidence, args.result,
                        strict_markers=not args.allow_fail_markers)
        print(f"CERRADO {args.ingest}: {fijado}")
        ledger = load(Path(args.ledger))
        print(f"PENDIENTES={summarize(ledger)['total']} CERRADOS={summarize(ledger)['closed']}")
        return 0

    ledger = load(Path(args.ledger))
    errors = validate(ledger)
    if not args.no_doc_check:
        errors.extend(doc_path_errors(Path(args.doc)))

    summary = summarize(ledger)
    if args.json:
        print(json.dumps({**summary, "errors": errors, "ok": not errors}, ensure_ascii=False))
    elif args.report:
        print(report(ledger))
    else:
        print(f"PENDIENTES={summary['total']} CERRADOS={summary['closed']} BLOQUEADOS={summary['blocked']}")
        for err in errors:
            print(f"ERROR {err}", file=sys.stderr)
        print(f"RESULTADO={'OK' if not errors else 'FALLA'}")

    if errors:
        return 1
    if args.strict_closed and summary["blocked"]:
        print(f"BLOQUEADOS={summary['blocked']} {','.join(summary['blocked_ids'])}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
