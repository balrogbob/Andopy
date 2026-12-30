"""Who made it: Ed25519 signatures (RFC 8032) in plain Python, for the things that players pass to each other.

    secret = new_key()                        # 32 bytes, kept on the player's own device and never sent
    public = public_key(secret)               # 32 bytes, that anybody may have: "the same one who made the last one"
    mark = sign(secret, message)              # 64 bytes
    verify(public, message, mark)             # True if it's theirs, and not a bit of it has been changed

It says who made something, not that it's harmless: what's in it is checked for itself (see clay.rebuild). It takes a
few thousandths of a second and isn't hardened against somebody measuring that on the same computer.
"""
import hashlib
import os

P = 2 ** 255 - 19
L = 2 ** 252 + 27742317777372353535851937790883648493
D = -121665 * pow(121666, P - 2, P) % P
ROOT = pow(2, (P - 1) // 4, P)


def _add(a, b):
    """Points as (X, Y, Z, T): x = X/Z, y = Y/Z, xy = T/Z."""
    e, f = (a[1] - a[0]) * (b[1] - b[0]) % P, (a[1] + a[0]) * (b[1] + b[0]) % P
    c, d = 2 * a[3] * b[3] * D % P, 2 * a[2] * b[2] % P
    e, f, g, h = f - e, d - c, d + c, f + e
    return e * f % P, g * h % P, f * g % P, e * h % P


def _times(n, a):
    out = (0, 1, 1, 0)
    while n > 0:
        if n & 1:
            out = _add(out, a)
        a, n = _add(a, a), n >> 1
    return out


def _x(y, odd):
    """The x of a point from its y, or None if there's none."""
    if y >= P:
        return None
    q = (y * y - 1) * pow(D * y * y + 1, P - 2, P) % P
    if q == 0:
        return None if odd else 0
    x = pow(q, (P + 3) // 8, P)
    if (x * x - q) % P:
        x = x * ROOT % P
    if (x * x - q) % P:
        return None
    return P - x if (x & 1) != odd else x


_Y = 4 * pow(5, P - 2, P) % P
_X = _x(_Y, 0)
BASE = _X, _Y, 1, _X * _Y % P


def _pack(a):
    z = pow(a[2], P - 2, P)
    x, y = a[0] * z % P, a[1] * z % P
    return (y | (x & 1) << 255).to_bytes(32, "little")


def _unpack(b):
    y = int.from_bytes(b, "little")
    odd, y = y >> 255, y & (1 << 255) - 1
    x = _x(y, odd)
    return None if x is None else (x, y, 1, x * y % P)


def _number(*parts):
    return int.from_bytes(hashlib.sha512(b"".join(parts)).digest(), "little")


def _spread(secret):
    if len(secret) != 32:
        raise ValueError("a secret key is 32 bytes")
    h = hashlib.sha512(secret).digest()
    a = int.from_bytes(h[:32], "little")
    return a & (1 << 254) - 8 | 1 << 254, h[32:]


def new_key():
    """A secret key: 32 bytes that nobody else has."""
    return os.urandom(32)


def public_key(secret):
    return _pack(_times(_spread(secret)[0], BASE))


def sign(secret, message):
    a, more = _spread(secret)
    who = _pack(_times(a, BASE))
    r = _number(more, message) % L
    at = _pack(_times(r, BASE))
    return at + ((r + _number(at, who, message) % L * a) % L).to_bytes(32, "little")


def verify(public, message, mark):
    """Whether the mark's that key's, on this very message. Never raises for bytes that aren't a key or a mark."""
    if len(public) != 32 or len(mark) != 64:
        return False
    a, r, s = _unpack(public), _unpack(mark[:32]), int.from_bytes(mark[32:], "little")
    if a is None or r is None or s >= L:
        return False
    one, two = _times(s, BASE), _add(r, _times(_number(mark[:32], public, message) % L, a))
    return (one[0] * two[2] - two[0] * one[2]) % P == 0 and (one[1] * two[2] - two[1] * one[2]) % P == 0
