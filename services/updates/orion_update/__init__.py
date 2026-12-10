"""ORION OS — servicio de actualizaciones firmadas (hito H3).

API publica:
    from orion_update import ed25519, channel
    channel.apply_update(...)  # verifica firma Ed25519 y hashes antes de tocar el cliente

Todo es stdlib puro (solo `hashlib`, `json`, `os`, `tempfile`).
"""

from __future__ import annotations

from . import channel, ed25519

__all__ = ["channel", "ed25519", "__version__"]
__version__ = "0.1.0"
