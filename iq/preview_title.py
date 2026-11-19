#!/usr/bin/env python3
"""
Превью меню IQ-теста без клиента: рисует JSON заголовков экранов (их пишет /iqadmin preview в
plugins/LobbyMenuPlugin/iq-preview) по тем же правилам, что клиент: шрифты и картинки из iq/assets,
ширина символа - самый правый непрозрачный столбец + 1, верх клетки на 6 + 7 - ascent. Поверх
полупрозрачно - сетка слотов сундука и инвентаря, чтобы видеть, куда кликать.

Запуск: python3 -I preview_title.py <папка с *.json> [папка для png]
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from iq_png import Canvas, hexc, png_decode  # noqa: E402

ASSETS = os.path.join(HERE, "assets")
WING = 88
PAD = 12
SCALE = 2
LABEL_X, LABEL_Y = 8, 6
NAMED = {"white": 0xFFFFFF, "gray": 0xAAAAAA, "dark_gray": 0x555555, "red": 0xFF5555, "green": 0x55FF55,
         "yellow": 0xFFFF55, "gold": 0xFFAA00, "aqua": 0x55FFFF, "light_purple": 0xFF55FF}


class Font:
    def __init__(self, key):
        ns, name = key.split(":", 1)
        path = os.path.join(ASSETS, ns, "font", name + ".json")
        self.providers = json.load(open(path, encoding="utf-8"))["providers"] if os.path.exists(path) else []
        self.cache = {}

    def glyph(self, ch):
        """(advance, пиксели или None, ascent, высота)."""
        if ch in self.cache:
            return self.cache[ch]
        result = None
        for p in self.providers:
            if p["type"] == "space" and ch in p["advances"]:
                result = (p["advances"][ch], None, 0, 0)
            elif p["type"] == "reference" and ch == " ":
                result = (4, None, 0, 0)
            elif p["type"] == "bitmap":
                rows = p["chars"]
                for r, line in enumerate(rows):
                    if ch in line:
                        ns, rel = p["file"].split(":", 1)
                        w, h, img = sheet(os.path.join(ASSETS, ns, "textures", rel))
                        cw, chh = w // len(rows[0]), h // len(rows)
                        c = line.index(ch)
                        cell = [row[c * cw:(c + 1) * cw] for row in img[r * chh:(r + 1) * chh]]
                        height = p.get("height", 8)
                        scale = height / chh
                        actual = 0
                        for x in range(cw - 1, -1, -1):
                            if any(cell[y][x][3] for y in range(chh)):
                                actual = x + 1
                                break
                        result = (int(0.5 + actual * scale) + 1, (cell, scale), p["ascent"], height)
                        break
            if result:
                break
        if result is None:
            result = (6, None, 0, 0)
            print("нет символа", hex(ord(ch)), "в шрифте")
        self.cache[ch] = result
        return result


SHEETS = {}


def sheet(path):
    if path not in SHEETS:
        SHEETS[path] = png_decode(open(path, "rb").read())
    return SHEETS[path]


FONTS = {}


def font(key):
    if key not in FONTS:
        FONTS[key] = Font(key)
    return FONTS[key]


def flatten(node, style, out):
    if isinstance(node, str):
        node = {"text": node}
    style = dict(style)
    for k in ("color", "font", "bold"):
        if k in node:
            style[k] = node[k]
    if node.get("text"):
        out.append((node["text"], style))
    for child in node.get("extra", []):
        flatten(child, style, out)


def color_of(value):
    if value is None:
        return 0x404040
    if value.startswith("#"):
        return int(value[1:], 16)
    return NAMED.get(value, 0xFFFFFF)


def render(component, out_path):
    cv = Canvas(176 + 2 * WING + 2 * PAD, 222 + 2 * PAD, hexc("2b2b2b"))
    ox, oy = WING + PAD, PAD
    # ванильное окно сундука под фоном - видно, если фон не перекрыл
    cv.rect(ox, oy, ox + 175, oy + 221, hexc("c6c6c6"))
    parts = []
    flatten(component, {}, parts)
    x = LABEL_X
    for text, style in parts:
        f = font(style.get("font", "minecraft:default"))
        rgb = color_of(style.get("color"))
        bold = style.get("bold", False)
        for ch in text:
            advance, pixels, ascent, height = f.glyph(ch)
            if pixels:
                cell, scale = pixels
                top = LABEL_Y + 7 - ascent
                for dy in range(height):
                    sy = int(dy / scale)
                    for dx in range(int(len(cell[0]) * scale)):
                        sx = int(dx / scale)
                        px = cell[sy][sx]
                        if px[3]:
                            c = tuple(px[i] * ((rgb >> (16 - 8 * i)) & 255) // 255 for i in range(3)) + (255,)
                            for b in ((0, 1) if bold else (0,)):
                                cv.put(ox + x + dx + b, oy + top + dy, c)
            x += advance + (1 if bold else 0)  # GlyphInfo.getBoldOffset() = 1 и у пробелов
    # сетка слотов
    grid = hexc("00ff88")
    slots = [(8 + c * 18, 18 + r * 18) for r in range(6) for c in range(9)]
    slots += [(8 + c * 18, 140 + r * 18) for r in range(3) for c in range(9)] + [(8 + c * 18, 198) for c in range(9)]
    for sx, sy in slots:
        for i in range(16):
            for (gx, gy) in ((sx + i, sy - 1), (sx + i, sy + 16), (sx - 1, sy + i), (sx + 16, sy + i)):
                if i % 3 == 0:
                    cv.put(ox + gx, oy + gy, grid)
    big = Canvas(cv.w * SCALE, cv.h * SCALE)
    for y in range(cv.h):
        for x in range(cv.w):
            c = cv.px[y][x]
            big.rect(x * SCALE, y * SCALE, x * SCALE + SCALE - 1, y * SCALE + SCALE - 1, c)
    big.save(out_path)


def main():
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) > 2 else src
    for name in sorted(os.listdir(src)):
        if name.endswith(".json"):
            render(json.load(open(os.path.join(src, name), encoding="utf-8")),
                   os.path.join(dst, name[:-5] + ".png"))
            print("готово:", name)


if __name__ == "__main__":
    main()
