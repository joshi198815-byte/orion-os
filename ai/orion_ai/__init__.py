"""ORION AI — núcleo de permisos por capacidad (hito H8, capa verificable).

Estado honesto: **no hay modelo ni inferencia acá**. Lo que existe es la pieza
que decide si una capacidad pedida por un agente se concede, y que es la que no
se puede dejar para después: un agente sin política de permisos es ejecución
arbitraria con otro nombre.

Regla de oro del diseño: **deny por defecto**. Una capacidad sin regla explícita
no se concede; y si hay conflicto, `deny` gana sobre `ask`, que gana sobre
`allow`, salvo que una regla más específica diga otra cosa.
"""

from __future__ import annotations

from .policy import (
    ApprovalRequired,
    Decision,
    PermissionDenied,
    PolicyEngine,
    PolicyError,
    Rule,
)

__all__ = [
    "ApprovalRequired",
    "Decision",
    "PermissionDenied",
    "PolicyEngine",
    "PolicyError",
    "Rule",
    "__version__",
]
__version__ = "0.1.0"
