"""Política energética: de un `PowerState` a un perfil y, si toca, una acción.

Los umbrales son explícitos y validados; no hay números mágicos repartidos por
el código. La regla de seguridad es la de systemd/logind y es la que un usuario
espera en un portátil:

- con batería crítica y sin cargar, se suspende (no se apaga en silencio);
- con batería baja, se avisa **antes** de suspender;
- con corriente alterna, se prefiere rendimiento salvo batería baja.

El consumidor (panel de energía, `orion-powerd`) aplica la decisión; acá se
decide, no se ejecuta.
"""

from __future__ import annotations

from dataclasses import dataclass

from .state import PowerState

PROFILES = ("performance", "balanced", "powersave")
ACTIONS = ("none", "notify_low", "notify_critical", "suspend")


class PolicyError(ValueError):
    """Umbrales incoherentes o fuera de rango."""


@dataclass(frozen=True)
class PowerPolicy:
    """Umbrales en porcentaje. El orden debe ser estrictamente decreciente."""

    notify_below: int = 20
    critical_below: int = 10
    suspend_below: int = 3
    performance_above: int = 50

    def __post_init__(self) -> None:
        for name in ("notify_below", "critical_below", "suspend_below", "performance_above"):
            value = getattr(self, name)
            if not 0 <= value <= 100:
                raise PolicyError(f"{name} debe estar entre 0 y 100 (recibí {value})")
        if not self.suspend_below <= self.critical_below <= self.notify_below:
            raise PolicyError(
                "los umbrales deben cumplir suspend_below <= critical_below <= notify_below "
                f"(recibí {self.suspend_below}/{self.critical_below}/{self.notify_below})"
            )


@dataclass(frozen=True)
class Decision:
    profile: str
    action: str
    reason: str


def choose_profile(state: PowerState, policy: PowerPolicy | None = None) -> str:
    """Perfil de rendimiento coherente con el suministro actual."""
    policy = policy or PowerPolicy()
    if not state.battery_present:
        return "performance"  # escritorio/VM: no hay nada que ahorrar
    if state.percent is not None and state.percent <= policy.critical_below:
        return "powersave"
    if state.on_ac or state.charging:
        if state.percent is not None and state.percent >= policy.performance_above:
            return "performance"
        return "balanced"
    return "powersave"


def decide(state: PowerState, policy: PowerPolicy | None = None) -> Decision:
    """Perfil + acción. Suspender gana sobre cualquier notificación."""
    policy = policy or PowerPolicy()
    profile = choose_profile(state, policy)

    if not state.battery_present:
        return Decision(profile, "none", "sin batería: alimentación de red")

    if state.on_ac or state.charging:
        return Decision(profile, "none", "conectado a corriente")

    percent = state.percent
    if percent is None:
        # El driver no expone capacidad: no se puede decidir por umbral y
        # suspender a ciegas sería destruir trabajo del usuario.
        return Decision(profile, "none", "el driver no expone 'capacity': sin umbral aplicable")

    if percent <= policy.suspend_below:
        return Decision(
            profile, "suspend", f"batería al {percent}% (<= {policy.suspend_below}%): suspender"
        )
    if percent <= policy.critical_below:
        return Decision(
            profile, "notify_critical", f"batería al {percent}% (<= {policy.critical_below}%)"
        )
    if percent <= policy.notify_below:
        return Decision(
            profile, "notify_low", f"batería al {percent}% (<= {policy.notify_below}%)"
        )
    return Decision(profile, "none", f"batería al {percent}%: sin acción")
