"""PNG и рисование для ассетов IQ-теста: декодер/энкодер PNG без зависимостей и холст RGBA."""
import struct
import zlib


# --- PNG ----------------------------------------------------------------------------------------
def png_decode(data):
    """Минимальный декодер PNG (8 бит, типы 0/2/3/4/6) -> (w, h, rows RGBA)."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, plte, trns = 8, b"", None, None
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            w, h, depth, ctype = struct.unpack(">IIBB", body[:10])
        elif kind == b"PLTE":
            plte = body
        elif kind == b"tRNS":
            trns = body
        elif kind == b"IDAT":
            idat += body
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[ctype]
    assert depth == 8 or ctype in (0, 3), "меньше 8 бит - только серый и палитра"
    raw = zlib.decompress(idat)
    bpp = max(1, channels * depth // 8)            # байт на пиксель для фильтров
    stride = (w * channels * depth + 7) // 8
    rows, prev, i = [], bytearray(stride), 0
    for _ in range(h):
        ftype = raw[i]
        line = bytearray(raw[i + 1:i + 1 + stride])
        i += 1 + stride
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if ftype == 1:
                line[x] = (line[x] + a) & 255
            elif ftype == 2:
                line[x] = (line[x] + b) & 255
            elif ftype == 3:
                line[x] = (line[x] + (a + b) // 2) & 255
            elif ftype == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(line)
        prev = line
    if depth < 8:
        # распаковываем 1/2/4 бита на пиксель в байты; серый масштабируем к 0..255
        mask, unpacked = (1 << depth) - 1, []
        for line in rows:
            values = []
            for x in range(w):
                bit = x * depth
                v = (line[bit // 8] >> (8 - depth - bit % 8)) & mask
                values.append(v * 255 // mask if ctype == 0 else v)
            unpacked.append(values)
        rows = unpacked
    out = []
    for line in rows:
        rgba = []
        for x in range(w):
            if ctype == 6:
                rgba.append(tuple(line[x * 4:x * 4 + 4]))
            elif ctype == 4:
                g, al = line[x * 2], line[x * 2 + 1]
                rgba.append((g, g, g, al))
            elif ctype == 2:
                r, g, b = line[x * 3:x * 3 + 3]
                rgba.append((r, g, b, 255))
            elif ctype == 0:
                g = line[x]
                rgba.append((g, g, g, 255))
            else:
                idx = line[x]
                r, g, b = plte[idx * 3:idx * 3 + 3]
                al = trns[idx] if trns is not None and idx < len(trns) else 255
                rgba.append((r, g, b, al))
        out.append(rgba)
    return w, h, out


def png_encode(pixels):
    h, w = len(pixels), len(pixels[0])
    raw = b"".join(b"\x00" + bytes(c for px in row for c in px) for row in pixels)

    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xffffffff)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


# --- рисование ----------------------------------------------------------------------------------
def hexc(value, alpha=255):
    value = value.lstrip("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16), alpha)


def mix(c1, c2, t):
    return tuple(round(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)) + (255,)


class Canvas:
    def __init__(self, w, h, fill=(0, 0, 0, 0)):
        self.w, self.h = w, h
        self.px = [[fill] * w for _ in range(h)]

    def put(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[y][x] = c

    def rect(self, x0, y0, x1, y1, c):
        """Закрашивает прямоугольник [x0, x1] x [y0, y1] включительно."""
        for y in range(max(0, y0), min(self.h - 1, y1) + 1):
            row = self.px[y]
            for x in range(max(0, x0), min(self.w - 1, x1) + 1):
                row[x] = c

    def frame(self, x0, y0, x1, y1, c):
        self.rect(x0, y0, x1, y0, c)
        self.rect(x0, y1, x1, y1, c)
        self.rect(x0, y0, x0, y1, c)
        self.rect(x1, y0, x1, y1, c)

    def vgradient(self, x0, y0, x1, y1, top, bottom):
        for y in range(y0, y1 + 1):
            t = 0 if y1 == y0 else (y - y0) / (y1 - y0)
            self.rect(x0, y, x1, y, mix(top, bottom, t))

    def round_corners(self, x0, y0, x1, y1, bg):
        for (cx, cy, dx, dy) in ((x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)):
            self.put(cx, cy, bg)
            self.put(cx + dx, cy, bg)
            self.put(cx, cy + dy, bg)

    def blit(self, other, x0, y0):
        """Кладёт холст other поверх (прозрачные пиксели пропускаются)."""
        for y in range(other.h):
            for x in range(other.w):
                c = other.px[y][x]
                if c[3]:
                    self.put(x0 + x, y0 + y, c)

    def to_png(self):
        return png_encode(self.px)

    def save(self, path):
        import os
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(self.to_png())
