"""Motor de permisos por capacidad para ORION AI.

Una **capacidad** es lo que un agente quiere hacer, con forma
`dominio.recurso.accion` (`filesystem.read`, `process.exec`, `network.egress`).
Un **recurso** acota el alcance (`/home/orion/*`, `github.com`).

Precedencia, de mayor a menor:

1. La regla **más específica** (más segmentos de capacidad y recurso distinto de
   `*`) gana sobre las genéricas.
2. En igual especificidad: `deny` > `ask` > `allow`. Un `deny` nunca se puede
   "ablandar" con un `allow` igual de específico: si dos reglas discrepan en el
   mismo nivel, se falla cerrado.
3. Sin reglas que apliquen: `default_effect`, `deny` salvo que se configure otra
   cosa explícitamente.

Cada evaluación queda auditada (`engine.audit`), incluidas las denegaciones por
defecto: sin ese registro no se puede responder "¿quién hizo qué y con qué
permiso?".
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass, field
from typing import Iterable, Literal

Effect = Literal["allow", "deny", "ask"]
EFFECTS: tuple[Effect, ...] = ("allow", "deny", "ask")
_EFFECT_RANK = {"deny": 3, "ask": 2, "allow": 1}

_SEGMENT = r"[a-z][a-z0-9_]*"
# Una capacidad consultada necesita **al menos dos** segmentos: 'filesystem' a
# secas no dice qué acción se pide y no se puede conceder ni denegar con sentido.
CAPABILITY_RE = re.compile(rf"^{_SEGMENT}(\.{_SEGMENT})+$")
# Una regla sí puede nombrar una rama entera ('filesystem' o 'filesystem.*').
RULE_CAPABILITY_RE = re.compile(rf"^{_SEGMENT}(\.{_SEGMENT})*$")


class PolicyError(ValueError):
    """Reglas mal formadas o política incoherente."""


class PermissionDenied(PermissionError):
    """La capacidad se denegó. El mensaje nombra la regla aplicada."""

    def __init__(self, decision: "Decision") -> None:
        super().__init__(
            f"capacidad denegada: {decision.capability}"
            f"{f' sobre {decision.resource}' if decision.resource else ''} "
            f"(regla={decision.rule_id or 'default'})"
        )
        self.decision = decision


class ApprovalRequired(PermissionError):
    """La capacidad requiere confirmación humana y no se preguntó."""

    def __init__(self, decision: "Decision") -> None:
        super().__init__(
            f"capacidad sujeta a aprobación: {decision.capability}"
            f"{f' sobre {decision.resource}' if decision.resource else ''} "
            f"(regla={decision.rule_id or 'default'})"
        )
        self.decision = decision


@dataclass(frozen=True)
class Rule:
    id: str
    effect: Effect
    capability: str
    resource: str = "*"

    def __post_init__(self) -> None:
        if not self.id or not self.id.strip():
            raise PolicyError("toda regla necesita un id no vacío")
        if self.effect not in EFFECTS:
            raise PolicyError(f"efecto inválido {self.effect!r}: debe ser allow, deny o ask")
        if self.capability == "*":
            return
        wildcard = self.capability.endswith(".*")
        base = self.capability[:-2] if wildcard else self.capability
        if not base or not RULE_CAPABILITY_RE.match(base):
            raise PolicyError(
                f"capacidad inválida {self.capability!r}: forma 'dominio.recurso.accion' "
                "(o 'dominio.*' para toda la rama)"
            )

    @property
    def segments(self) -> int:
        return len(self.capability.rstrip(".*").split("."))

    def matches(self, capability: str, resource: str | None) -> bool:
        if self.capability == "*":
            capability_ok = True
        elif self.capability.endswith(".*"):
            branch = self.capability[:-1]  # "filesystem.*" -> "filesystem."
            capability_ok = capability == self.capability[:-2] or capability.startswith(branch)
        else:
            capability_ok = capability == self.capability
        if not capability_ok:
            return False
        if self.resource == "*":
            return True
        return fnmatch.fnmatchcase(resource or "", self.resource)

    def specificity(self) -> tuple[int, int]:
        """(segmentos de capacidad, recurso concreto) — más alto = más específico."""
        return (self.segments, 0 if self.resource == "*" else 1)


@dataclass(frozen=True)
class Decision:
    capability: str
    resource: str | None
    effect: Effect
    rule_id: str | None
    reason: str

    @property
    def allowed(self) -> bool:
        return self.effect == "allow"

    def as_dict(self) -> dict:
        return {
            "capability": self.capability,
            "resource": self.resource,
            "effect": self.effect,
            "rule_id": self.rule_id,
            "reason": self.reason,
        }


@dataclass
class PolicyEngine:
    """Conjunto de reglas + evaluación con auditoría."""

    rules: tuple[Rule, ...] = field(default_factory=tuple)
    default_effect: Effect = "deny"
    _audit: list[Decision] = field(default_factory=list, init=False, repr=False)

    def __post_init__(self) -> None:
        if self.default_effect not in EFFECTS:
            raise PolicyError(f"default_effect inválido {self.default_effect!r}")
        if self.default_effect == "allow":
            raise PolicyError(
                "default_effect='allow' no se permite: la política debe fallar cerrada"
            )
        seen = set()
        for rule in self.rules:
            if rule.id in seen:
                raise PolicyError(f"id de regla duplicado: {rule.id!r}")
            seen.add(rule.id)

    @classmethod
    def from_dicts(cls, rules: Iterable[dict], default_effect: Effect = "deny") -> "PolicyEngine":
        return cls(
            rules=tuple(
                Rule(
                    id=str(r.get("id", "")),
                    effect=str(r.get("effect", "")),  # type: ignore[arg-type]
                    capability=str(r.get("capability", "")),
                    resource=str(r.get("resource", "*")),
                )
                for r in rules
            ),
            default_effect=default_effect,
        )

    @property
    def audit(self) -> tuple[Decision, ...]:
        """Decisiones en orden, sólo lectura."""
        return tuple(self._audit)

    def explain(self, capability: str, resource: str | None = None) -> Decision:
        """Calcula la decisión y la registra."""
        if not capability or not CAPABILITY_RE.match(capability):
            raise PolicyError(
                f"capacidad mal formada {capability!r}: se espera 'dominio.recurso.accion'"
            )
        candidates = [r for r in self.rules if r.matches(capability, resource)]
        if not candidates:
            decision = Decision(
                capability=capability,
                resource=resource,
                effect=self.default_effect,
                rule_id=None,
                reason="sin regla aplicable: se aplica el default (falla cerrada)",
            )
            self._audit.append(decision)
            return decision

        best = max(
            candidates,
            key=lambda r: (r.specificity(), _EFFECT_RANK[r.effect]),
        )
        why = (
            f"regla {best.id!r} ({best.effect}) "
            f"capacidad={best.capability} recurso={best.resource}"
        )
        decision = Decision(
            capability=capability,
            resource=resource,
            effect=best.effect,
            rule_id=best.id,
            reason=why,
        )
        self._audit.append(decision)
        return decision

    def check(
        self,
        capability: str,
        resource: str | None = None,
        *,
        approved: bool = False,
    ) -> Decision:
        """Como `explain`, pero exige `allow`.

        `approved=True` es la confirmación humana explícita y sólo sirve para
        reglas `ask`: un `deny` sigue denegando aunque el llamador diga que sí.
        """
        decision = self.explain(capability, resource)
        if decision.effect == "deny":
            raise PermissionDenied(decision)
        if decision.effect == "ask" and not approved:
            raise ApprovalRequired(decision)
        return decision
