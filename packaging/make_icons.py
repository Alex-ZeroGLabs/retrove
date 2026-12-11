"""Draw Retrove's icon (the four colors of the interface as a game pad cross on
a dark tile) and write it as PNG (Linux), ICO (Windows) and ICNS (macOS) into icons/.
Standard library only: python3 packaging/make_icons.py
"""
import os
import struct
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "icons")
BASE = 1024
TILE = (0x11, 0x11, 0x11)
CENTRE = (0x3a, 0x3a, 0x3a)
COLORS = [(0xd7, 0x26, 0x3d), (0xf2, 0xb1, 0x34), (0x2f, 0x9e, 0x44), (0x3b, 0x6f, 0xd4)]


def inside_round_rect(x, y, x0, y0, x1, y1, r):
    if x < x0 or x > x1 or y < y0 or y > y1:
        return False
    cx = min(max(x, x0 + r), x1 - r)
    cy = min(max(y, y0 + r), y1 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def draw():
    """RGBA rows at BASE size, 2x2 supersampled."""
    m = 100                       # margin of the tile (macOS-style 824 px tile)
    t0, t1 = m, BASE - m
    tr = 185                      # tile corner radius
    s = 210                       # side of each cell of the cross
    g = 26                        # gap between cells
    q0 = (BASE - (3 * s + 2 * g)) / 2
    # A game pad's cross: the four colors of the interface around a grey centre.
    cells = [((1, 0), COLORS[0]), ((2, 1), COLORS[1]), ((1, 2), COLORS[3]),
             ((0, 1), COLORS[2]), ((1, 1), CENTRE)]
    squares = []
    for (cx, cy), col in cells:
        x0 = q0 + cx * (s + g)
        y0 = q0 + cy * (s + g)
        squares.append((x0, y0, x0 + s, y0 + s, col))
    rows = []
    for y in range(BASE):
        row = bytearray()
        for x in range(BASE):
            acc = [0, 0, 0, 0]
            for sy in (0.25, 0.75):
                for sx in (0.25, 0.75):
                    px, py = x + sx, y + sy
                    if not inside_round_rect(px, py, t0, t0, t1, t1, tr):
                        continue
                    col = TILE
                    for x0, y0, x1, y1, c in squares:
                        if x0 <= px < x1 and y0 <= py < y1:
                            col = c
                            break
                    acc[0] += col[0]; acc[1] += col[1]; acc[2] += col[2]; acc[3] += 255
            n = 4
            a = acc[3] // n
            if a:
                k = acc[3] // 255  # covered samples
                row += bytes((acc[0] // k, acc[1] // k, acc[2] // k, a))
            else:
                row += b"\0\0\0\0"
        rows.append(row)
    return rows


def shrink(rows, size):
    """Box-filter the BASE image down to size x size (premultiplied)."""
    f = BASE // size
    out = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            r = g = b = a = 0
            for yy in range(y * f, y * f + f):
                src = rows[yy]
                for xx in range(x * f, x * f + f):
                    i = xx * 4
                    al = src[i + 3]
                    r += src[i] * al; g += src[i + 1] * al; b += src[i + 2] * al; a += al
            if a:
                row += bytes((r // a, g // a, b // a, a // (f * f)))
            else:
                row += b"\0\0\0\0"
        out.append(row)
    return out


def png(rows):
    size = len(rows)
    raw = b"".join(b"\0" + bytes(r) for r in rows)

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def ico(pngs):
    """ICO holding PNG images (Windows Vista and later)."""
    head = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    entries, data = b"", b""
    for size, blob in pngs:
        d = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", d, d, 0, 0, 1, 32, len(blob), offset + len(data))
        data += blob
    return head + entries + data


def icns(pngs):
    types = {16: b"icp4", 32: b"icp5", 64: b"icp6", 128: b"ic07", 256: b"ic08", 512: b"ic09", 1024: b"ic10"}
    body = b"".join(types[s] + struct.pack(">I", len(b) + 8) + b for s, b in pngs if s in types)
    return b"icns" + struct.pack(">I", len(body) + 8) + body


def main():
    os.makedirs(OUT, exist_ok=True)
    full = draw()
    sizes = {s: png(full if s == BASE else shrink(full, s)) for s in (16, 32, 64, 128, 256, 512, 1024)}
    with open(os.path.join(OUT, "retrove.png"), "wb") as f:
        f.write(sizes[512])
    with open(os.path.join(OUT, "retrove.ico"), "wb") as f:
        f.write(ico([(s, sizes[s]) for s in (16, 32, 64, 128, 256)]))
    with open(os.path.join(OUT, "retrove.icns"), "wb") as f:
        f.write(icns(sorted(sizes.items())))
    print("Icons written to", OUT)


if __name__ == "__main__":
    main()
