"""ORION Server — perfil declarativo validado (hito H8).

Lo que existe: el manifiesto del perfil y el validador que impide que un perfil
"server" se genere con la seguridad abierta (firewall por defecto en accept,
root por SSH con contraseña, actualizaciones de seguridad apagadas). Lo que **no**
existe: la ISO/imagen de servidor ni el instalador remoto; el plan que devuelve
`plan()` es la entrada que consumirá ese instalador.
"""

from __future__ import annotations

from .profile import (
    ProfileError,
    Step,
    load_manifest,
    plan,
    validate_manifest,
)

__all__ = [
    "ProfileError",
    "Step",
    "load_manifest",
    "plan",
    "validate_manifest",
    "__version__",
]
__version__ = "0.1.0"
