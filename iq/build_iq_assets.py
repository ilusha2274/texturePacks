#!/usr/bin/env python3
"""
Ассеты IQ-теста лобби (LobbyMenuPlugin, пакет iq): фоны меню, шрифты для текста внутри меню, картинки
вопросов-головоломок и таблица ширин для плагина.

Как это работает. Меню теста - обычный сундук 6x9, но в его заголовок плагин вставляет:
  1) символ шрифта hypetrain:iq - картинку 352x222 (фон окна вдвое шире сундука, по 88 пикселей с
     каждой стороны), сдвинутую отрицательными пробелами на нужное место;
  2) строки текста шрифтами hypetrain:iq_t<Y> - их строка рисуется на высоте Y пикселей от верха
     окна (другой ascent), а не в заголовке;
  3) картинки головоломок - шрифт hypetrain:iq_pic.
Горизонталь задаётся пробелами шрифта hypetrain:iq (\\uF800.. от -512 до +512 пикселей). Чтобы
считать позицию курсора, плагину нужны точные ширины символов: клиент считает их по пикселям
картинки шрифта (BitmapProvider: самый правый непрозрачный столбец + 1). Поэтому картинки шрифта
копируются из ванильного client.jar в своё пространство имён (hypetrain:font/iq/vanilla_*.png) -
чужой пак со шрифтом их не перебьёт, и ширины у клиента всегда совпадают с нашей таблицей.

Запуск: python3 -I build_iq_assets.py [путь к client.jar]
Результат: iq/assets (кладётся поверх общего пака в build-test.sh) и в ресурсы плагина
iq/font-widths.txt и iq/picture-questions.yml.
"""
import json
import os
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from iq_png import Canvas, hexc, mix, png_decode  # noqa: E402
import puzzles  # noqa: E402

DEFAULT_JAR = os.path.expanduser("~/Library/Application Support/minecraft/versions/1.21.11/1.21.11.jar")
ASSETS = os.path.join(HERE, "assets")
PLUGIN_RES = os.path.join(HERE, "..", "..", "Plugins", "LobbyMenuPlugin", "src", "main", "resources", "iq")

# --- геометрия (обязана совпадать с IqLayout в плагине) -----------------------------------------
WIN_W, H = 176, 222          # окно сундука 6x9 вместе с инвентарём игрока
WING = 88                    # фон шире окна на столько с каждой стороны
W = WIN_W + 2 * WING         # ширина фона
LABEL_Y = 6                  # ванилла рисует заголовок окна на этой высоте
HEADER_TOP = 6               # шапка
STRIP_TOP = 23               # полоса над панелью (ряд 0 сундука)
PANEL_LINES = [40 + 10 * i for i in range(8)]       # строки панели вопроса: 40..110
OPTION_LETTER_TOPS = [65, 99]                        # буквы вариантов-картинок
BAR_SLOT_Y = [139, 157, 175, 197]                    # верх слотов: 3 ряда инвентаря + хотбар
BAR_TEXT = [y + 4 for y in BAR_SLOT_Y]
BIG_TOP = 52                                         # крупное число результата (высота 16)
WING_HINT_LINES = [162, 172, 182]                    # подсказка в правом крыле (по центру крыла)
LINE_TOPS = sorted(set([HEADER_TOP, STRIP_TOP] + PANEL_LINES + OPTION_LETTER_TOPS + BAR_TEXT + WING_HINT_LINES))
PIP_TOP = 8                                          # полоска прогресса в шапке (ascent = 13 - 8 <= высоты 5)

# картинки головоломок (координаты окна; x - от левого края сундука, может быть отрицательным)
STEM_CENTER_X = -2
STEM_AREA = (52, 122)                                # по вертикали: от строки вопроса до низа панели
OPTION_TOPS = [52, 87]                               # два ряда вариантов
OPTION_COLUMNS = [128, 200]                          # левый край ячеек вариантов

SPACE_BASE = 0xF800
# Фон режется на две половины по 176: клиент кладёт картинки шрифтов в атлас 256x256
# (FontTexture), символ шире 256 не помещается и не рисуется, а текст после него съезжает.
GLYPH_BG = {"question": (0xE100, 0xE103), "intro": (0xE101, 0xE104), "result": (0xE102, 0xE105)}
ATLAS = 256
GLYPH_PIP = {"done": 0xE110, "current": 0xE111, "todo": 0xE112}
PIC_BASE = 0xE200            # картинки головоломок: по 9 символов на вопрос

VANILLA_SHEETS = {"minecraft:font/ascii.png": "vanilla_ascii", "minecraft:font/accented.png": "vanilla_accented",
                  "minecraft:font/nonlatin_european.png": "vanilla_nonlatin"}

# Палитра «гуава»: тёмно-зелёная кожура - фон, мякоть (коралл/розовый) - акценты, кремовые семечки -
# текст и светлые детали, светлая зелень - «да». Плоские заливки без градиентов и узоров.
PAL = {
    "outer": hexc("161f19"), "edge": hexc("6f8f5c"), "edge_dark": hexc("2c3b2f"),
    "head_top": hexc("26352b"), "head_bottom": hexc("223027"),
    "strip": hexc("1d2821"), "panel": hexc("1a241d"), "panel_dot": hexc("1a241d"), "panel_edge": hexc("2c3b2f"),
    "gap": hexc("141b16"), "wing": hexc("1a241d"), "wing_dot": hexc("1a241d"),
    "bar": hexc("223027"), "bar_hi": hexc("2f4133"), "bar_lo": hexc("151d17"),
    "dim": hexc("1d2821"), "dim_hi": hexc("26352b"), "dim_lo": hexc("151d17"),
    "green": hexc("5f8a4a"), "green_hi": hexc("86ad6a"), "green_lo": hexc("3e5c31"),
    "red": hexc("b85c58"), "red_hi": hexc("d9827b"), "red_lo": hexc("7d3a37"),
    "violet": hexc("c97b72"), "violet_hi": hexc("e8a097"), "violet_lo": hexc("8c4f49"),
}
BADGES = [("e48a7e", "a85a52"), ("f2b8aa", "b98577"), ("a9c98a", "6f8f5c"), ("efe0bf", "b3a27c")]

BRAIN = [
    "...XXX.XXX...",
    "..XoooXoooX..",
    ".XoooXoooooX.",
    "XooXooooXoooX",
    "XoooooXooooXX",
    "XoXooooooXooX",
    "XooooXoooooX.",
    ".XoooXooXooX.",
    "..XXoooXXXX..",
    "....XXXX.....",
]


def wx(x):
    """Координата окна -> координата на фоне (фон начинается на WING левее окна)."""
    return x + WING


# ------------------------------------------------------------------ фоны
def draw_brain(cv, x0, y0, scale=1):
    for dy, line in enumerate(BRAIN):
        for dx, ch in enumerate(line):
            if ch in "Xo":
                color = hexc("b8605a") if ch == "X" else hexc("f0a598")
                cv.rect(x0 + dx * scale, y0 + dy * scale, x0 + dx * scale + scale - 1, y0 + dy * scale + scale - 1, color)


def bar(cv, index, body, hi, lo, badge=None):
    top = BAR_SLOT_Y[index] - 1
    x0, x1, y0, y1 = wx(7), wx(168), top, top + 17
    cv.rect(x0, y0, x1, y1, body)
    cv.rect(x0, y0, x1, y0, hi)
    cv.rect(x0, y1, x1, y1, lo)
    cv.rect(x0, y0, x0, y1, hi)
    cv.rect(x1, y0, x1, y1, lo)
    if badge:
        light, dark = hexc(badge[0]), hexc(badge[1])
        cv.rect(x0 + 2, y0 + 2, x0 + 15, y1 - 2, light)
        cv.frame(x0 + 2, y0 + 2, x0 + 15, y1 - 2, dark)
        cv.rect(x0 + 3, y0 + 3, x0 + 14, y0 + 3, mix(light, hexc("ffffff"), 0.35))


def base_window(exit_button):
    cv = Canvas(W, H, PAL["outer"])
    cv.frame(0, 0, W - 1, H - 1, PAL["edge_dark"])
    cv.frame(1, 1, W - 2, H - 2, PAL["edge"])
    cv.round_corners(0, 0, W - 1, H - 1, (0, 0, 0, 0))
    # шапка
    cv.vgradient(2, 2, W - 3, 16, PAL["head_top"], PAL["head_bottom"])
    cv.rect(2, 17, W - 3, 17, PAL["edge"])
    draw_brain(cv, 6, 4)
    # полоса (ряд 0 сундука) и панель вопроса (ряды 1..5)
    cv.rect(5, 19, W - 6, 33, PAL["strip"])
    cv.frame(5, 19, W - 6, 33, PAL["panel_edge"])
    cv.rect(5, 35, W - 6, 124, PAL["panel"])
    for y in range(38, 124, 6):
        for x in range(9, W - 8, 6):
            cv.put(x, y, PAL["panel_dot"])
    cv.frame(5, 35, W - 6, 124, PAL["panel_edge"])
    # кнопка «Выйти» на слотах 3-5 ряда 0
    if exit_button:
        x0, x1 = wx(61) - 1, wx(114) + 1               # слоты 3-5 ряда 0 - по центру окна
        cv.rect(x0, 19, x1, 33, PAL["red"])
        cv.rect(x0, 19, x1, 19, PAL["red_hi"])
        cv.rect(x0, 33, x1, 33, PAL["red_lo"])
        cv.rect(x0, 19, x0, 33, PAL["red_hi"])
        cv.rect(x1, 19, x1, 33, PAL["red_lo"])
    # низ: разделитель, крылья по бокам от кнопок ответов
    cv.rect(2, 126, W - 3, 136, PAL["gap"])
    cv.rect(20, 131, W - 21, 131, PAL["edge_dark"])
    for x0, x1 in ((5, wx(4)), (wx(171), W - 6)):
        cv.rect(x0, 138, x1, 216, PAL["wing"])
        for y in range(141, 215, 5):
            for x in range(x0 + 3, x1 - 1, 5):
                cv.put(x, y, PAL["wing_dot"])
        cv.frame(x0, 138, x1, 216, PAL["panel_edge"])
    draw_brain(cv, 24, 150, 4)
    return cv


def bg_question():
    cv = base_window(exit_button=True)
    for i in range(4):
        bar(cv, i, PAL["bar"], PAL["bar_hi"], PAL["bar_lo"], BADGES[i])
    return cv


def bg_intro():
    cv = base_window(exit_button=False)
    bar(cv, 0, PAL["green"], PAL["green_hi"], PAL["green_lo"])
    bar(cv, 3, PAL["red"], PAL["red_hi"], PAL["red_lo"])
    return cv


def bg_result():
    cv = base_window(exit_button=False)
    cv.rect(wx(40), 49, wx(136), 71, PAL["bar"])
    cv.frame(wx(40), 49, wx(136), 71, PAL["edge_dark"])
    for i in range(2):
        bar(cv, i, PAL["dim"], PAL["dim_hi"], PAL["dim_lo"])
    bar(cv, 2, PAL["green"], PAL["green_hi"], PAL["green_lo"])     # «Купить пересдачу» / «Пересдать»
    bar(cv, 3, PAL["violet"], PAL["violet_hi"], PAL["violet_lo"])
    return cv


def pip(fill, edge):
    cv = Canvas(7, 5)
    cv.rect(0, 0, 6, 4, hexc(edge))
    cv.rect(1, 1, 5, 3, hexc(fill))
    return cv


# ------------------------------------------------------------------ шрифты
def vanilla_providers(jar):
    with zipfile.ZipFile(jar) as z:
        return json.loads(z.read("assets/minecraft/font/include/default.json"))["providers"]


def copy_vanilla_sheets(jar):
    out_dir = os.path.join(ASSETS, "hypetrain", "textures", "font", "iq")
    os.makedirs(out_dir, exist_ok=True)
    with zipfile.ZipFile(jar) as z:
        for source, name in VANILLA_SHEETS.items():
            ns, path = source.split(":", 1)
            with open(os.path.join(out_dir, name + ".png"), "wb") as f:
                f.write(z.read(f"assets/{ns}/textures/{path}"))


def own_providers(providers):
    """Ванильные битмап-провайдеры, но с картинками из нашего пространства имён."""
    out = []
    for p in providers:
        if p["type"] == "bitmap" and p["file"] in VANILLA_SHEETS:
            q = dict(p)
            q["file"] = f"hypetrain:font/iq/{VANILLA_SHEETS[p['file']]}.png"
            out.append(q)
    return out


def shifted(providers, top, big=False):
    """
    Строка с верхом обычных букв на высоте top окна (ванилла рисует верх клетки на LABEL_Y + 7 - ascent).
    Пробел - ПЕРВЫМ провайдером, как в ванильном default.json: в ascii.png тоже есть клетка пробела,
    но пустая (ширина 1 вместо 4) - стоит битмапам оказаться раньше, и каждый пробел съедает 3 пикселя.
    """
    out = [{"type": "space", "advances": {" ": 4}}]
    for p in providers:
        q = dict(p)
        if big:
            q["height"] = 16
            q["ascent"] = LABEL_Y + 7 - top
        else:
            q["ascent"] = p["ascent"] - (top - LABEL_Y)
        if q["ascent"] > q.get("height", 8):
            raise SystemExit(f"ascent {q['ascent']} > height для строки {top}")
        out.append(q)
    return out


def glyph_widths(jar, providers, scale_height=None):
    """Ширина (advance) символа так, как её считает клиент (BitmapProvider.Definition)."""
    widths = {}
    with zipfile.ZipFile(jar) as z:
        for p in providers:
            sheet = [k for k, v in VANILLA_SHEETS.items() if p["file"].endswith(v + ".png")][0]
            ns, path = sheet.split(":", 1)
            iw, ih, img = png_decode(z.read(f"assets/{ns}/textures/{path}"))
            rows = p["chars"]
            cell_w, cell_h = iw // len(rows[0]), ih // len(rows)
            scale = (scale_height or p.get("height", 8)) / cell_h
            for r, line in enumerate(rows):
                for c, ch in enumerate(line):
                    if ch in ("\u0000", " ") or ord(ch) in widths:
                        continue
                    actual = 0
                    for x in range(cell_w - 1, -1, -1):
                        if any(img[r * cell_h + y][c * cell_w + x][3] != 0 for y in range(cell_h)):
                            actual = x + 1
                            break
                    widths[ord(ch)] = int(0.5 + actual * scale) + 1
    widths[ord(" ")] = 4
    return widths


def image_advance(cv):
    """Ширина символа-картинки у клиента: самый правый непрозрачный столбец + 1, плюс 1."""
    for x in range(cv.w - 1, -1, -1):
        if any(cv.px[y][x][3] for y in range(cv.h)):
            return x + 2
    return 1


def write_json(rel, obj):
    path = os.path.join(ASSETS, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=True, indent=1)


# ------------------------------------------------------------------ картинки вопросов
def build_pictures(widths_out):
    """Картинки головоломок: шрифт hypetrain:iq_pic и picture-questions.yml для плагина."""
    tex_dir = os.path.join(ASSETS, "hypetrain", "textures", "font", "iq", "pic")
    shutil.rmtree(tex_dir, ignore_errors=True)
    providers, yaml_lines, cp = [], [], PIC_BASE
    for q in puzzles.generate():
        qid = q["id"]
        stem_cp = 0
        if q["stem"] is not None:
            stem = q["stem"]
            stem.save(os.path.join(tex_dir, f"{qid}_stem.png"))
            low, high = STEM_AREA
            top = low + (high - low - stem.h) // 2
            providers.append({"type": "bitmap", "file": f"hypetrain:font/iq/pic/{qid}_stem.png", "height": stem.h,
                              "ascent": LABEL_Y + 7 - top, "chars": [chr(cp)]})
            widths_out[cp] = image_advance(stem)
            stem_cp, cp = cp, cp + 1
        option_cps = []
        for i, option in enumerate(q["options"]):
            name = f"{qid}_opt{i}.png"
            option.save(os.path.join(tex_dir, name))
            pair = []
            for top in OPTION_TOPS:
                providers.append({"type": "bitmap", "file": f"hypetrain:font/iq/pic/{name}", "height": option.h,
                                  "ascent": LABEL_Y + 7 - top, "chars": [chr(cp)]})
                widths_out[cp] = image_advance(option)
                pair.append(cp)
                cp += 1
            option_cps.append(pair)
        # варианты одного вопроса обязаны различаться
        images = [bytes(c for row in o.px for px in row for c in px) for o in q["options"]]
        if len(set(images)) != 4:
            raise SystemExit(f"{qid}: одинаковые картинки вариантов")
        yaml_lines.append(f"  - id: {qid}")
        yaml_lines.append(f"    level: {q['level']}")
        yaml_lines.append(f"    text: \"{q['text']}\"")
        yaml_lines.append(f"    stem: {stem_cp}")
        yaml_lines.append("    options: [" + ", ".join(f"[{a}, {b}]" for a, b in option_cps) + "]")
    write_json("hypetrain/font/iq_pic.json", {"providers": providers})
    header = ("# Сгенерировано texture-packs/iq/build_iq_assets.py (puzzles.py) - не править руками.\n"
              "# Вопросы с картинками: stem - символ картинки условия (0 - нет), options - варианты, ПЕРВЫЙ\n"
              "# верный; у каждого два символа - для верхнего и нижнего ряда вариантов (шрифт hypetrain:iq_pic).\n"
              "questions:\n")
    with open(os.path.join(PLUGIN_RES, "picture-questions.yml"), "w", encoding="utf-8") as f:
        f.write(header + "\n".join(yaml_lines) + "\n")
    return len(yaml_lines) // 5


def validate_fonts():
    """
    Клиент отвергает битмап-провайдер с ascent больше height (и тогда весь пак не грузится), с
    картинкой, не делящейся на сетку символов, или без файла, а символ больше атласа 256x256 не
    рисует вовсе. Проверяем всё сгенерированное.
    """
    problems = []
    font_dir = os.path.join(ASSETS, "hypetrain", "font")
    for name in sorted(os.listdir(font_dir)):
        for p in json.load(open(os.path.join(font_dir, name), encoding="utf-8"))["providers"]:
            if p["type"] != "bitmap":
                continue
            height = p.get("height", 8)
            if p["ascent"] > height:
                problems.append(f"{name}: {p['file']} ascent {p['ascent']} > height {height}")
            ns, rel = p["file"].split(":", 1)
            path = os.path.join(ASSETS, ns, "textures", rel)
            if not os.path.isfile(path):
                problems.append(f"{name}: нет файла {path}")
                continue
            w, h, _ = png_decode(open(path, "rb").read())
            rows = p["chars"]
            cell_w, cell_h = w // len(rows[0]), h // len(rows)
            scale = height / cell_h
            if cell_w * scale > ATLAS or height > ATLAS:
                problems.append(f"{name}: {p['file']} символ больше атласа {ATLAS}x{ATLAS} - клиент его не нарисует")
            if w % len(rows[0]) or h % len(rows) or any(len(r) != len(rows[0]) for r in rows):
                problems.append(f"{name}: {p['file']} не делится на сетку символов")
    if problems:
        raise SystemExit("Ошибки в шрифтах пака:\n" + "\n".join(problems))


def main():
    jar = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_JAR
    if not os.path.isfile(jar):
        raise SystemExit(f"Нет client.jar: {jar}")
    shutil.rmtree(os.path.join(ASSETS, "hypetrain"), ignore_errors=True)
    os.makedirs(PLUGIN_RES, exist_ok=True)
    copy_vanilla_sheets(jar)
    providers = own_providers(vanilla_providers(jar))

    tex = os.path.join(ASSETS, "hypetrain", "textures", "font", "iq")
    for name, make in (("question", bg_question), ("intro", bg_intro), ("result", bg_result)):
        full = make()
        for side, x0 in (("l", 0), ("r", W // 2)):
            half = Canvas(W // 2, H)
            for y in range(H):
                half.px[y] = full.px[y][x0:x0 + W // 2]
            half.save(os.path.join(tex, f"bg_{name}_{side}.png"))
    pip("a9c98a", "6f8f5c").save(os.path.join(tex, "pip_done.png"))
    pip("f3ebdd", "e48a7e").save(os.path.join(tex, "pip_current.png"))
    pip("2c3b2f", "3a4d3e").save(os.path.join(tex, "pip_todo.png"))

    ui = [{"type": "space", "advances": {}}]
    for k in range(10):
        ui[0]["advances"][chr(SPACE_BASE + k)] = -(1 << k)
        ui[0]["advances"][chr(SPACE_BASE + 0x10 + k)] = 1 << k
    for name, codes in GLYPH_BG.items():
        for side, code in zip(("l", "r"), codes):
            ui.append({"type": "bitmap", "file": f"hypetrain:font/iq/bg_{name}_{side}.png", "height": H,
                       "ascent": LABEL_Y + 7, "chars": [chr(code)]})
    for name, code in GLYPH_PIP.items():
        ui.append({"type": "bitmap", "file": f"hypetrain:font/iq/pip_{name}.png", "height": 5,
                   "ascent": LABEL_Y + 7 - PIP_TOP, "chars": [chr(code)]})
    write_json("hypetrain/font/iq.json", {"providers": ui})

    for top in LINE_TOPS:
        write_json(f"hypetrain/font/iq_t{top}.json", {"providers": shifted(providers, top)})
    ascii_only = [p for p in providers if p["file"].endswith("vanilla_ascii.png")]
    write_json(f"hypetrain/font/iq_big_t{BIG_TOP}.json", {"providers": shifted(ascii_only, BIG_TOP, big=True)})
    write_json("hypetrain/items/iq_blank.json", {"model": {"type": "minecraft:empty"}})

    pictures = {}
    count = build_pictures(pictures)
    validate_fonts()

    normal = glyph_widths(jar, providers)
    big = glyph_widths(jar, ascii_only, scale_height=16)
    with open(os.path.join(PLUGIN_RES, "font-widths.txt"), "w", encoding="utf-8") as f:
        f.write("# Сгенерировано texture-packs/iq/build_iq_assets.py - не править руками.\n")
        f.write("# N <код> <ширина> - текст, B - крупный текст (высота 16), P - картинки головоломок.\n")
        for prefix, table in (("N", normal), ("B", big), ("P", pictures)):
            for code in sorted(table):
                f.write(f"{prefix} {code} {table[code]}\n")
    print(f"ассеты: {ASSETS}; картинок-вопросов: {count}; символов: {len(normal)}")


if __name__ == "__main__":
    main()
