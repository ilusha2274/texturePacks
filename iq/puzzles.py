"""
Вопросы IQ-теста с картинками: процедурные головоломки «продолжи ряд», «чего не хватает в таблице»
и «найди лишнюю». Всё рисуется пиксель-артом; правильный ответ получается по построению, а
неправильные варианты - изменением одного-двух признаков правильного (каждый вариант проверяется
на уникальность картинки). Генерация детерминированная (фиксированный seed) - пересборка пака
даёт те же вопросы.

Используется из build_iq_assets.py: generate() -> список вопросов с холстами.
"""
import math
import random

from iq_png import Canvas, hexc, mix

# Цвета фигур из палитры гуавы (имена - для кода, игроку не показываются): различимы между собой
# и на тёмно-зелёных ячейках.
COLORS = {
    "pink": hexc("f2a2a0"), "cyan": hexc("8fc7b0"), "lime": hexc("a9cf80"),
    "gold": hexc("e9c46e"), "white": hexc("f3ebdd"), "orange": hexc("e47c62"), "violet": hexc("c49ac0"),
}
CELL_BG = hexc("223027")
CELL_EDGE = hexc("3a4d3e")
CELL_HI = hexc("2f4133")
QUESTION_BG = hexc("3a2f2c")

SHAPES = ["circle", "square", "triangle", "diamond"]
SEQ_CELL, SEQ_GAP = 26, 4
MATRIX_CELL, MATRIX_GAP = 22, 2
OPTION_CELL = 30

SEQUENCE_TEXT = "Что должно стоять на месте знака вопроса?"
MATRIX_TEXT = "Какой фигуры не хватает в таблице?"
ODD_TEXT = "Какая из фигур лишняя?"


# ------------------------------------------------------------------ фигуры
def inside(shape, dx, dy, r):
    if shape == "circle":
        return dx * dx + dy * dy <= r * r
    if shape == "square":
        return abs(dx) <= r * 0.85 and abs(dy) <= r * 0.85
    if shape == "diamond":
        return abs(dx) + abs(dy) <= r * 1.05
    if shape == "triangle":
        top, bottom = -r, r * 0.8
        if dy < top or dy > bottom:
            return False
        half = (dy - top) / (bottom - top) * r
        return abs(dx) <= half
    raise ValueError(shape)


def draw_shape(cv, cx, cy, r, shape, color, fill="full"):
    """Фигура с центром (cx, cy): fill - full, outline или half (заполнена нижняя половина)."""
    for y in range(int(cy - r - 2), int(cy + r + 3)):
        for x in range(int(cx - r - 2), int(cx + r + 3)):
            dx, dy = x + 0.5 - cx, y + 0.5 - cy
            if not inside(shape, dx, dy, r):
                continue
            edge = not inside(shape, dx, dy, r - 1.6)
            if fill == "full" or edge or (fill == "half" and dy >= 0):
                cv.put(x, y, color if not edge or fill != "full" else mix(color, hexc("000000"), 0.25))


DOT_LAYOUT = {
    1: [(1, 1)], 2: [(0, 0), (2, 2)], 3: [(0, 0), (1, 1), (2, 2)], 4: [(0, 0), (2, 0), (0, 2), (2, 2)],
    5: [(0, 0), (2, 0), (1, 1), (0, 2), (2, 2)], 6: [(0, 0), (0, 1), (0, 2), (2, 0), (2, 1), (2, 2)],
    7: [(0, 0), (0, 1), (0, 2), (1, 1), (2, 0), (2, 1), (2, 2)],
    8: [(0, 0), (1, 0), (2, 0), (0, 1), (2, 1), (0, 2), (1, 2), (2, 2)],
    9: [(x, y) for y in range(3) for x in range(3)],
}


def draw_dots(cv, cx, cy, size, count, color):
    step = size * 0.27
    radius = max(1.6, size * 0.085)
    for gx, gy in DOT_LAYOUT[count]:
        draw_shape(cv, cx + (gx - 1) * step, cy + (gy - 1) * step, radius, "circle", color)


def draw_line(cv, x0, y0, x1, y1, color, width=2.0):
    length = math.hypot(x1 - x0, y1 - y0)
    steps = int(length * 3) + 1
    for i in range(steps + 1):
        t = i / steps
        px, py = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
        for oy in range(-2, 3):
            for ox in range(-2, 3):
                if math.hypot(ox, oy) <= width / 2:
                    cv.put(int(px + ox), int(py + oy), color)


def draw_hand(cv, cx, cy, size, angle, color, length=0.38):
    """Стрелка «часов»: angle в градусах, 0 - вверх, по часовой."""
    rad = math.radians(angle)
    r = size * length
    draw_line(cv, cx, cy, cx + math.sin(rad) * r, cy - math.cos(rad) * r, color, 2.2)
    draw_shape(cv, cx, cy, 1.8, "circle", COLORS["white"])


def draw_clock_face(cv, cx, cy, size):
    r = size * 0.42
    for a in range(0, 360, 45):
        rad = math.radians(a)
        cv.put(int(cx + math.sin(rad) * r), int(cy - math.cos(rad) * r), CELL_HI)


ARROW = [
    "....X....",
    "...XXX...",
    "..XXXXX..",
    ".XX.X.XX.",
    "....X....",
    "....X....",
    "....X....",
    "....X....",
]
HOOK = [  # несимметричная фигура «крючок» - отличается от своего зеркального отражения
    "XX..",
    "X...",
    "X...",
    "XXX.",
]


def rotate(grid, quarter_turns):
    for _ in range(quarter_turns % 4):
        grid = ["".join(grid[len(grid) - 1 - r][c] for r in range(len(grid))) for c in range(len(grid[0]))]
    return grid


def mirror(grid):
    return [row[::-1] for row in grid]


def draw_grid(cv, cx, cy, grid, pixel, color):
    h, w = len(grid), len(grid[0])
    x0 = int(round(cx - w * pixel / 2))
    y0 = int(round(cy - h * pixel / 2))
    for gy, row in enumerate(grid):
        for gx, ch in enumerate(row):
            if ch == "X":
                cv.rect(x0 + gx * pixel, y0 + gy * pixel, x0 + gx * pixel + pixel - 1, y0 + gy * pixel + pixel - 1, color)


def draw_question_mark(cv, cx, cy, size):
    mark = [
        ".XXX.",
        "X...X",
        "....X",
        "...X.",
        "..X..",
        "..X..",
        ".....",
        "..X..",
    ]
    draw_grid(cv, cx, cy, mark, max(2, size // 10), COLORS["white"])


def render(spec, size):
    """Ячейка size x size с фигурой по описанию spec (dict) или знаком вопроса (None)."""
    cv = Canvas(size, size, CELL_BG if spec is not None else QUESTION_BG)
    cv.frame(0, 0, size - 1, size - 1, CELL_EDGE)
    cv.rect(1, 1, size - 2, 1, CELL_HI)
    c = size / 2
    if spec is None:
        draw_question_mark(cv, c, c, size)
        return cv
    kind = spec["kind"]
    color = COLORS[spec.get("color", "white")]
    if kind == "shape":
        draw_shape(cv, c, c, size * spec.get("scale", 0.32), spec["shape"], color, spec.get("fill", "full"))
    elif kind == "dots":
        draw_dots(cv, c, c, size, spec["count"], color)
    elif kind == "hand":
        draw_clock_face(cv, c, c, size)
        for i, angle in enumerate(spec["angles"]):
            hand_color = COLORS[spec["colors"][i]] if "colors" in spec else color
            draw_hand(cv, c, c, size, angle, hand_color, 0.38 if i == 0 else 0.26)
    elif kind == "arrow":
        draw_grid(cv, c, c, rotate(ARROW, spec["turns"]), max(1, size // 13), color)
    elif kind == "hook":
        grid = rotate(mirror(HOOK) if spec.get("mirrored") else HOOK, spec["turns"])
        draw_grid(cv, c, c, grid, max(2, size // 7), color)
    elif kind == "multi":
        count, r = spec["count"], size * 0.13
        spots = {1: [(0, 0)], 2: [(-1, 0), (1, 0)], 3: [(-1, 0.85), (1, 0.85), (0, -0.85)]}[count]
        for sx, sy in spots:
            draw_shape(cv, c + sx * size * 0.22, c + sy * size * 0.2, r, spec["shape"], color, spec.get("fill", "full"))
    else:
        raise ValueError(kind)
    return cv


def key(spec):
    return tuple(sorted((k, tuple(v) if isinstance(v, list) else v) for k, v in spec.items()))


# ------------------------------------------------------------------ сборка картинок вопроса
def sequence_stem(specs):
    """Ряд: ячейки specs + знак вопроса."""
    cells = specs + [None]
    width = len(cells) * SEQ_CELL + (len(cells) - 1) * SEQ_GAP
    cv = Canvas(width, SEQ_CELL)
    for i, spec in enumerate(cells):
        cv.blit(render(spec, SEQ_CELL), i * (SEQ_CELL + SEQ_GAP), 0)
    return cv


def matrix_stem(grid):
    """Таблица 3x3 (None - пропуск)."""
    size = 3 * MATRIX_CELL + 2 * MATRIX_GAP
    cv = Canvas(size, size)
    for r in range(3):
        for col in range(3):
            cv.blit(render(grid[r][col], MATRIX_CELL), col * (MATRIX_CELL + MATRIX_GAP), r * (MATRIX_CELL + MATRIX_GAP))
    return cv


def unique_options(correct, candidates, rng):
    """Правильный вариант + 3 неправильных с разными картинками."""
    seen = {key(correct)}
    picked = [correct]
    rng.shuffle(candidates)
    for spec in candidates:
        if key(spec) not in seen:
            seen.add(key(spec))
            picked.append(spec)
        if len(picked) == 4:
            return picked
    raise ValueError("мало вариантов для " + repr(correct))


# ------------------------------------------------------------------ виды головоломок
def seq_dots(rng, step):
    color = rng.choice(list(COLORS))
    if step > 0:
        start = rng.randint(1, 9 - 4 * step)
    else:
        start = rng.randint(1 - 4 * step, 9)
    counts = [start + i * step for i in range(5)]
    answer = counts[4]
    correct = {"kind": "dots", "count": answer, "color": color}
    wrong = [{"kind": "dots", "count": n, "color": color} for n in range(1, 10) if n != answer and abs(n - answer) <= 3]
    wrong.append({"kind": "dots", "count": answer, "color": rng.choice([c for c in COLORS if c != color])})
    stem = [{"kind": "dots", "count": n, "color": color} for n in counts[:4]]
    return SEQUENCE_TEXT, sequence_stem(stem), unique_options(correct, wrong, rng), None


def seq_hand(rng, step):
    color = rng.choice(list(COLORS))
    start = rng.randrange(0, 360, 45)
    angles = [(start + i * step) % 360 for i in range(5)]
    correct = {"kind": "hand", "angles": [angles[4]], "color": color}
    wrong = [{"kind": "hand", "angles": [a], "color": color} for a in range(0, 360, 45) if a != angles[4]]
    stem = [{"kind": "hand", "angles": [a], "color": color} for a in angles[:4]]
    return SEQUENCE_TEXT, sequence_stem(stem), unique_options(correct, wrong, rng), None


def seq_alternate(rng):
    a_shape, b_shape = rng.sample(SHAPES, 2)
    a_color, b_color = rng.sample(list(COLORS), 2)
    a = {"kind": "shape", "shape": a_shape, "color": a_color}
    b = {"kind": "shape", "shape": b_shape, "color": b_color}
    other = rng.choice([s for s in SHAPES if s not in (a_shape, b_shape)])
    wrong = [b, {"kind": "shape", "shape": a_shape, "color": b_color},
             {"kind": "shape", "shape": b_shape, "color": a_color},
             {"kind": "shape", "shape": other, "color": a_color}]
    return SEQUENCE_TEXT, sequence_stem([a, b, a, b]), unique_options(dict(a), wrong, rng), None


def seq_grow(rng):
    shape = rng.choice(SHAPES)
    color = rng.choice(list(COLORS))
    scales = [0.14, 0.2, 0.26, 0.32, 0.4]
    spec = lambda s: {"kind": "shape", "shape": shape, "color": color, "scale": s}
    wrong = [spec(0.2), spec(0.26), spec(0.32), spec(0.1),
             {"kind": "shape", "shape": rng.choice([s for s in SHAPES if s != shape]), "color": color, "scale": 0.4}]
    return SEQUENCE_TEXT, sequence_stem([spec(s) for s in scales[:4]]), unique_options(spec(0.4), wrong, rng), None


def seq_arrow_color(rng):
    c1, c2 = rng.sample(list(COLORS), 2)
    start = rng.randrange(4)
    direction = rng.choice([1, -1])
    items = [{"kind": "arrow", "turns": (start + direction * i) % 4, "color": c1 if i % 2 == 0 else c2} for i in range(5)]
    correct = items[4]
    wrong = [{"kind": "arrow", "turns": t, "color": col} for t in range(4) for col in (c1, c2)
             if not (t == correct["turns"] and col == correct["color"])]
    return SEQUENCE_TEXT, sequence_stem(items[:4]), unique_options(correct, wrong, rng), None


def seq_cycle_fill(rng):
    shapes = rng.sample(SHAPES, 3)
    color = rng.choice(list(COLORS))
    fills = ["full", "outline"]
    items = [{"kind": "shape", "shape": shapes[i % 3], "color": color, "fill": fills[i % 2]} for i in range(5)]
    correct = items[4]
    wrong = [{"kind": "shape", "shape": s, "color": color, "fill": f} for s in shapes + [s for s in SHAPES if s not in shapes]
             for f in fills if not (s == correct["shape"] and f == correct["fill"])]
    return SEQUENCE_TEXT, sequence_stem(items[:4]), unique_options(correct, wrong, rng), None


def seq_dots_color(rng):
    c1, c2 = rng.sample(list(COLORS), 2)
    start = rng.randint(1, 5)
    items = [{"kind": "dots", "count": start + i, "color": c1 if i % 2 == 0 else c2} for i in range(5)]
    correct = items[4]
    wrong = [{"kind": "dots", "count": n, "color": col} for n in range(max(1, correct["count"] - 2), min(9, correct["count"] + 2) + 1)
             for col in (c1, c2) if not (n == correct["count"] and col == correct["color"])]
    return SEQUENCE_TEXT, sequence_stem(items[:4]), unique_options(correct, wrong, rng), None


def seq_double_hand(rng):
    c1, c2 = rng.sample(list(COLORS), 2)
    s1, s2 = rng.randrange(0, 360, 45), rng.randrange(0, 360, 90)
    step1, step2 = rng.choice([45, -45]), rng.choice([90, -90])
    items = [{"kind": "hand", "angles": [(s1 + i * step1) % 360, (s2 + i * step2) % 360], "colors": [c1, c2]}
             for i in range(5)]
    correct = items[4]
    a1, a2 = correct["angles"]
    wrong = [{"kind": "hand", "angles": [x, y], "colors": [c1, c2]}
             for x in ((a1 + d) % 360 for d in (0, 45, -45, 90, 180)) for y in ((a2 + d) % 360 for d in (0, 90, 180))
             if (x, y) != (a1, a2)]
    return SEQUENCE_TEXT, sequence_stem(items[:4]), unique_options(correct, wrong, rng), None


def matrix_shape_count(rng):
    shapes = rng.sample(SHAPES, 3)
    counts = rng.sample([1, 2, 3], 3)
    color = rng.choice(list(COLORS))
    cell = lambda r, c: {"kind": "multi", "shape": shapes[r], "count": counts[c], "color": color}
    grid = [[cell(r, c) for c in range(3)] for r in range(3)]
    correct = grid[2][2]
    grid[2][2] = None
    wrong = [{"kind": "multi", "shape": s, "count": n, "color": color} for s in SHAPES for n in (1, 2, 3)
             if not (s == correct["shape"] and n == correct["count"])]
    return MATRIX_TEXT, matrix_stem(grid), unique_options(correct, wrong, rng), None


def matrix_shape_fill(rng):
    shapes = rng.sample(SHAPES, 3)
    fills = rng.sample(["outline", "half", "full"], 3)
    color = rng.choice(list(COLORS))
    cell = lambda r, c: {"kind": "shape", "shape": shapes[r], "fill": fills[c], "color": color}
    grid = [[cell(r, c) for c in range(3)] for r in range(3)]
    correct = grid[2][2]
    grid[2][2] = None
    wrong = [{"kind": "shape", "shape": s, "fill": f, "color": color} for s in SHAPES for f in ("outline", "half", "full")
             if not (s == correct["shape"] and f == correct["fill"])]
    return MATRIX_TEXT, matrix_stem(grid), unique_options(correct, wrong, rng), None


def odd_shape(rng):
    common, odd = rng.sample(SHAPES, 2)
    colors = rng.sample(list(COLORS), 4)
    same = [{"kind": "shape", "shape": common, "color": colors[i]} for i in range(3)]
    correct = {"kind": "shape", "shape": odd, "color": colors[3]}
    return ODD_TEXT, None, [correct] + same, None


def odd_count(rng):
    count = rng.randint(1, 3)
    color = rng.choice(list(COLORS))
    shapes = rng.sample(SHAPES, 4)
    same = [{"kind": "multi", "shape": shapes[i], "count": count, "color": color} for i in range(3)]
    correct = {"kind": "multi", "shape": shapes[3], "count": rng.choice([n for n in (1, 2, 3) if n != count]), "color": color}
    return ODD_TEXT, None, [correct] + same, None


def odd_hook(rng):
    color = rng.choice(list(COLORS))
    turns = rng.sample(range(4), 4)
    same = [{"kind": "hook", "turns": turns[i], "color": color} for i in range(3)]
    correct = {"kind": "hook", "turns": turns[3], "mirrored": True, "color": color}
    return ODD_TEXT, None, [correct] + same, None


PLAN = {
    "EASY": [lambda r: seq_dots(r, 1)] * 3 + [lambda r: seq_hand(r, rng_step(r, (45, 90)))] * 3
            + [seq_alternate] * 2 + [seq_grow] * 2 + [odd_shape] * 2,
    "MEDIUM": [lambda r: seq_dots(r, rng_step(r, (2, -2)))] * 2 + [seq_arrow_color] * 3 + [seq_cycle_fill] * 3
              + [seq_dots_color] * 2 + [odd_count] * 2,
    "HARD": [matrix_shape_count] * 4 + [matrix_shape_fill] * 3 + [odd_hook] * 3 + [seq_double_hand] * 2,
}


def rng_step(rng, choices):
    return rng.choice(choices)


def generate(seed=20261119):
    """Список вопросов: dict(id, level, text, stem: Canvas|None, options: [Canvas]*4, первый верный)."""
    rng = random.Random(seed)
    out = []
    for level, makers in PLAN.items():
        for i, maker in enumerate(makers, 1):
            text, stem, options, _ = maker(rng)
            out.append({
                "id": f"p{level[0].lower()}{i:02d}",
                "level": level,
                "text": text,
                "stem": stem,
                "options": [render(spec, OPTION_CELL) for spec in options],
            })
    return out
