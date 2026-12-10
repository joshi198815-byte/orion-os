"""Ed25519 (RFC 8032) en Python puro, sin dependencias externas.

Motivo: el sustrato de ORION (validador y tests) exige stdlib puro para
correr en cualquier host con CPython >= 3.8 y sin `pip`. `cryptography`
y `pynacl` no se asumen instalados en el guest ni en CI.

La aritmetica es de curva Edwards retorcida con coordenadas afinadas
(inversion modular por operacion). No es la variante mas rapida, pero es
correcta y portable; sirve para firmar manifiestos de actualizacion y
artefactos, no para un servicio de alto caudal.
"""

from __future__ import annotations

import hashlib

__all__ = ["publickey", "sign", "verify"]

# Parametros de Curve25519 / edwards25519.
_P = 2**255 - 19
_L = 2**252 + 27742317777372353535851937790883648493  # orden del subgrupo base


def _sha512(data: bytes) -> bytes:
    return hashlib.sha512(data).digest()


def _inv(x: int) -> int:
    return pow(x, _P - 2, _P)


def _bit(h: bytes, i: int) -> int:
    return (h[i >> 3] >> (i & 7)) & 1


_D = -121665 * _inv(121666) % _P
_I = pow(2, (_P - 1) // 4, _P)


def _xrecover(y: int) -> int:
    xx = (y * y - 1) * _inv(_D * y * y + 1)
    x = pow(xx, (_P + 3) // 8, _P)
    if (x * x - xx) % _P != 0:
        x = (x * _I) % _P
    if x % 2 != 0:
        x = _P - x
    return x


def _edwards_add(p, q):
    """Suma de puntos en coordenadas afines (a = -1)."""
    x1, y1 = p
    x2, y2 = q
    t = _D * x1 * x2 * y1 * y2
    x3 = (x1 * y2 + x2 * y1) * _inv(1 + t)
    y3 = (y1 * y2 + x1 * x2) * _inv(1 - t)
    return (x3 % _P, y3 % _P)


def _scalarmult(p, e: int):
    if e == 0:
        return (0, 1)
    q = _scalarmult(p, e // 2)
    q = _edwards_add(q, q)
    if e & 1:
        q = _edwards_add(q, p)
    return q


def _encode_point(p) -> bytes:
    x, y = p
    bits = [(y >> i) & 1 for i in range(255)] + [x & 1]
    return bytes(
        sum(bits[i * 8 + j] << j for j in range(8)) for i in range(32)
    )


def _decode_point(s: bytes):
    if len(s) != 32:
        raise ValueError("punto Ed25519 invalido: se esperaban 32 bytes")
    y = sum(_bit(s, i) << i for i in range(255))
    x = _xrecover(y)
    if (x & 1) != _bit(s, 255):
        x = _P - x
    p = (x, y)
    if (-x * x + y * y - 1 - _D * x * x * y * y) % _P != 0:
        raise ValueError("punto Ed25519 fuera de la curva")
    return p


_By = 4 * _inv(5) % _P
_Bx = _xrecover(_By)
_B = (_Bx % _P, _By % _P)


def _clamp(h: bytes) -> int:
    # a = 2^(b-2) + sum(2^i * bit(h,i) para i en 3..b-3): prefijo del hash escalar.
    return 2**254 + sum(2**i * _bit(h, i) for i in range(3, 254))


def _require_len(value: bytes, length: int, name: str) -> None:
    if not isinstance(value, (bytes, bytearray)) or len(value) != length:
        raise ValueError(f"{name} debe tener {length} bytes")


def publickey(seed: bytes) -> bytes:
    """Deriva la clave publica (32 bytes) a partir de la seed secreta (32 bytes)."""
    _require_len(bytes(seed), 32, "seed")
    h = _sha512(bytes(seed))
    a = _clamp(h)
    return _encode_point(_scalarmult(_B, a))


def sign(message: bytes, seed: bytes, public: bytes | None = None) -> bytes:
    """Firma determinista (64 bytes) estilo RFC 8032."""
    seed = bytes(seed)
    _require_len(seed, 32, "seed")
    if public is None:
        public = publickey(seed)
    public = bytes(public)
    _require_len(public, 32, "public")
    message = bytes(message)

    h = _sha512(seed)
    a = _clamp(h)
    r = int.from_bytes(_sha512(h[32:64] + message), "little") % _L
    r_enc = _encode_point(_scalarmult(_B, r))
    k = int.from_bytes(_sha512(r_enc + public + message), "little") % _L
    s = (r + k * a) % _L
    return r_enc + s.to_bytes(32, "little")


def verify(signature: bytes, message: bytes, public: bytes) -> bool:
    """Devuelve True solo si la firma es valida para el mensaje y la clave."""
    try:
        signature = bytes(signature)
        public = bytes(public)
        message = bytes(message)
    except TypeError:
        return False
    if len(signature) != 64 or len(public) != 32:
        return False
    try:
        r_point = _decode_point(signature[:32])
        a_point = _decode_point(public)
    except ValueError:
        return False
    s = int.from_bytes(signature[32:], "little")
    if s >= _L:
        return False
    k = int.from_bytes(_sha512(signature[:32] + public + message), "little") % _L
    left = _scalarmult(_B, s)
    right = _edwards_add(r_point, _scalarmult(a_point, k))
    return _encode_point(left) == _encode_point(right)
