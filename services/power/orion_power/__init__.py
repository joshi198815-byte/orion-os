"""ORION Power — política energética (hito H7, capa verificable).

Estado: **no** habla con D-Bus ni con logind todavía. Lee el estado real del
hardware desde sysfs y decide perfil/acción; el daemon que aplica la decisión
(`orion-powerd`) es otro paso. Lo que sí está probado: el parseo de sysfs tal
como lo expone el kernel, y la política con umbrales explícitos.
"""

from __future__ import annotations

from .policy import (
    Decision,
    PolicyError,
    PowerPolicy,
    choose_profile,
    decide,
)
from .state import PowerState, read_state

__all__ = [
    "Decision",
    "PolicyError",
    "PowerPolicy",
    "PowerState",
    "choose_profile",
    "decide",
    "read_state",
    "__version__",
]
__version__ = "0.1.0"
