"""Minimal PNG reading and writing with the standard library (plus numpy for arrays)."""

import struct
import zlib


def _chunk(kind, data):
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)


def encode_png(image):
    """Encode an HxWx3 or HxWx4 uint8 numpy array (or nested lists) as PNG bytes."""
    import numpy as np

    arr = np.asarray(image)
    if arr.dtype != np.uint8:
        arr = np.clip(arr, 0, 255).astype(np.uint8)
    if arr.ndim == 2:
        arr = np.stack([arr] * 3, axis=-1)
    h, w, channels = arr.shape
    if channels not in (3, 4):
        raise ValueError("image must have 3 (RGB) or 4 (RGBA) channels")
    colour_type = 2 if channels == 3 else 6
    rows = np.zeros((h, 1 + w * channels), dtype=np.uint8)  # filter byte 0 = None
    rows[:, 1:] = arr.reshape(h, w * channels)
    header = struct.pack(">IIBBBBB", w, h, 8, colour_type, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", header)
            + _chunk(b"IDAT", zlib.compress(rows.tobytes(), 9)) + _chunk(b"IEND", b""))


def encode_png16(gray):
    """Encode a 2-D array of 0..65535 values as a 16-bit greyscale PNG (heightmaps)."""
    import numpy as np

    arr = np.clip(np.asarray(gray), 0, 65535).astype(">u2")
    h, w = arr.shape
    rows = np.zeros((h, 1 + w * 2), dtype=np.uint8)
    rows[:, 1:] = arr.view(np.uint8).reshape(h, w * 2)
    header = struct.pack(">IIBBBBB", w, h, 16, 0, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", header)
            + _chunk(b"IDAT", zlib.compress(rows.tobytes(), 9)) + _chunk(b"IEND", b""))


def write_png16(path, gray):
    with open(path, "wb") as f:
        f.write(encode_png16(gray))


def write_png(path, image):
    with open(path, "wb") as f:
        f.write(encode_png(image))


def read_png(path):
    """Decode an 8-bit RGB/RGBA/grey/palette PNG to an HxWx4 uint8 array. Uses Pillow if present."""
    import numpy as np

    try:
        from PIL import Image
        with Image.open(path) as im:
            return np.asarray(im.convert("RGBA")).copy()
    except ImportError:
        pass

    with open(path, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path} is not a PNG")
    pos, idat, header, table, clear = 8, [], None, b"", b""
    while pos < len(data):
        length, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat.append(body)
        elif kind == b"PLTE":
            table = body
        elif kind == b"tRNS":
            clear = body
        pos += 12 + length
    w, h, depth, colour_type, _, _, interlace = header
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(colour_type)
    if depth != 8 or channels is None or interlace:
        raise ValueError("only 8-bit, non-interlaced grey/RGB/RGBA/palette PNGs are supported without Pillow")
    raw = zlib.decompress(b"".join(idat))
    stride = w * channels
    out = np.zeros((h, stride), dtype=np.int32)
    prev = np.zeros(stride, dtype=np.int32)
    for y in range(h):
        start = y * (stride + 1)
        kind = raw[start]
        line = np.frombuffer(raw, dtype=np.uint8, count=stride, offset=start + 1).astype(np.int32)
        if kind == 0:
            cur = line
        elif kind == 2:
            cur = (line + prev) & 255
        else:  # Sub, Average and Paeth depend on the pixel to the left: decode in order.
            cur = line.copy()
            for x in range(stride):
                a = cur[x - channels] if x >= channels else 0
                b = prev[x]
                c = prev[x - channels] if x >= channels else 0
                if kind == 1:
                    pred = a
                elif kind == 3:
                    pred = (a + b) // 2
                else:
                    p = a + b - c
                    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                    pred = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                cur[x] = (cur[x] + pred) & 255
        out[y] = cur
        prev = cur
    img = out.astype(np.uint8).reshape(h, w, channels)
    if colour_type == 3:
        rgba = np.full((256, 4), 255, np.uint8)
        rgba[:len(table) // 3, :3] = np.frombuffer(table, np.uint8).reshape(-1, 3)
        rgba[:len(clear), 3] = np.frombuffer(clear, np.uint8)
        img = rgba[img[:, :, 0]]
    elif channels == 1:
        img = np.concatenate([np.repeat(img, 3, axis=2), np.full((h, w, 1), 255, np.uint8)], axis=2)
    elif channels == 2:
        img = np.concatenate([np.repeat(img[:, :, :1], 3, axis=2), img[:, :, 1:]], axis=2)
    elif channels == 3:
        img = np.concatenate([img, np.full((h, w, 1), 255, np.uint8)], axis=2)
    return img
