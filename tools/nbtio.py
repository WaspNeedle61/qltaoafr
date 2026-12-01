"""Minimal NBT reader/writer (gzip structure files). Compounds are dicts, lists are
lists; typed scalars are wrapped with the helper classes so the writer picks the right tag."""
import gzip
import struct


class Byte(int): pass
class Short(int): pass
class Long(int): pass
class Float(float): pass
class IntArray(list): pass


class Typed(list):
    """A list with an explicit element tag id (needed for empty lists)."""

    def __init__(self, tag, items=()):
        super().__init__(items)
        self.tag = tag


def _name(out, s):
    b = s.encode("utf-8")
    out += struct.pack(">H", len(b)) + b


def _tag_of(v):
    if isinstance(v, Byte): return 1
    if isinstance(v, Short): return 2
    if isinstance(v, Long): return 4
    if isinstance(v, int): return 3
    if isinstance(v, Float): return 5
    if isinstance(v, float): return 6
    if isinstance(v, str): return 8
    if isinstance(v, IntArray): return 11
    if isinstance(v, list): return 9
    if isinstance(v, dict): return 10
    raise TypeError(type(v))


def _payload(out, v):
    t = _tag_of(v)
    if t == 1: out += struct.pack(">b", int(v))
    elif t == 2: out += struct.pack(">h", v)
    elif t == 3: out += struct.pack(">i", v)
    elif t == 4: out += struct.pack(">q", v)
    elif t == 5: out += struct.pack(">f", v)
    elif t == 6: out += struct.pack(">d", v)
    elif t == 8: _name(out, v)
    elif t == 11:
        out += struct.pack(">i", len(v))
        for x in v: out += struct.pack(">i", x)
    elif t == 9:
        if isinstance(v, Typed): et = v.tag
        elif v: et = _tag_of(v[0])
        else: et = 0
        out += struct.pack(">bi", et, len(v))
        for x in v: _payload(out, x)
    elif t == 10:
        for k, x in v.items():
            out += struct.pack(">b", _tag_of(x)); _name(out, k); _payload(out, x)
        out += b"\x00"


def dumps(root):
    out = bytearray(b"\x0a")
    _name(out, "")
    _payload(out, root)
    return gzip.compress(bytes(out), 9, mtime=0)


def loads(data):
    data = gzip.decompress(data)
    pos = [0]

    def rd(fmt):
        n = struct.calcsize(fmt)
        v = struct.unpack_from(fmt, data, pos[0]); pos[0] += n
        return v[0]

    def rs():
        n = rd(">H"); s = data[pos[0]:pos[0] + n].decode("utf-8"); pos[0] += n
        return s

    def pl(t):
        if t == 1: return rd(">b")
        if t == 2: return rd(">h")
        if t == 3: return rd(">i")
        if t == 4: return rd(">q")
        if t == 5: return rd(">f")
        if t == 6: return rd(">d")
        if t == 8: return rs()
        if t == 9:
            et = rd(">b"); n = rd(">i"); return [pl(et) for _ in range(n)]
        if t == 10:
            d = {}
            while True:
                tt = rd(">b")
                if tt == 0: return d
                k = rs(); d[k] = pl(tt)
        if t == 11:
            n = rd(">i"); return [rd(">i") for _ in range(n)]
        if t == 12:
            n = rd(">i"); return [rd(">q") for _ in range(n)]
        raise ValueError(t)

    assert rd(">b") == 10
    rs()
    return pl(10)
