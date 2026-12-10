"""ORION Network — perfiles de red validados y keyfiles de NetworkManager (H7).

Lo que existe: el modelo de perfil (DHCP o estático) con validación real de
direcciones, prefijo, gateway y MTU, y el render determinista del `.nmconnection`
que NetworkManager consume. Lo que **no** existe: el daemon que aplica el perfil
ni la UI del panel; ambos consumen esta capa.

`uuid` se deriva del nombre con `uuid5`, así que dos renders del mismo perfil dan
el mismo archivo: un `.nmconnection` que cambia de uuid en cada ejecución hace
que NetworkManager cree conexiones duplicadas.
"""

from __future__ import annotations

from .profiles import (
    Mode,
    NetworkProfile,
    ProfileError,
    parse_keyfile,
    render_keyfile,
    validate,
)

__all__ = [
    "Mode",
    "NetworkProfile",
    "ProfileError",
    "parse_keyfile",
    "render_keyfile",
    "validate",
    "__version__",
]
__version__ = "0.1.0"
