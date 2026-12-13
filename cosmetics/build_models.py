#!/usr/bin/env python3
"""Конвертер 3D-моделей косметики и реквизита из Blockbench (.bbmodel) в Java-формат ресурспака.

Запуск: python3 -I build_models.py  (из папки texture-packs/cosmetics/ или через network/build.sh).

Как добавить новую модель косметики (см. server/.ai/cosmetics-and-trades-plan.md, раздел 11):
1. Положить <item_code>.bbmodel (формат java_block) в эту папку.
   Бюджет производительности для массовой косметики: <= 45 кубов (цель 25-40), <= 220 видимых
   граней, текстура <= 128x128 (64x64 или 128x128).
2. Добавить запись "<item_code>": "<item_code>.bbmodel" в словарь MODELS ниже.
3. Пересобрать общий пак: ./network/build.sh.

Результат:
- assets/hypetrain/textures/item/cosmetic/<item_code>/<N>.png
- assets/hypetrain/models/item/cosmetic/<item_code>.json
- assets/hypetrain/items/cosmetic/<item_code>.json  (ключ item_model: hypetrain:cosmetic/<item_code>)
"""
import base64
import json
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS_ROOT = os.path.join(HERE, "assets")
ASSETS = os.path.join(ASSETS_ROOT, "hypetrain")
NAMESPACE = "hypetrain"

MODELS = {
    "ushanka_2027": "ushanka_2027.bbmodel",
    "gift": "gift.bbmodel",
}

# Бюджет производительности для массовой косметики (20-30+ игроков рядом в лобби, в т.ч. с шейдерами).
MAX_CUBES = 45
MAX_FACES = 220
MAX_TEXTURE_SIZE = 128
STRICT_BUDGET = True

ALLOWED_ANGLES = (-45.0, -22.5, 0.0, 22.5, 45.0)
FACE_KEYS = ("rotation", "cullface", "tintindex")
VALID_DISPLAY_KEYS = (
    "thirdperson_righthand",
    "thirdperson_lefthand",
    "firstperson_righthand",
    "firstperson_lefthand",
    "gui",
    "head",
    "ground",
    "fixed",
)
OCCLUSION_EPS = 1e-3


def r(value):
    return round(float(value), 4)


def write_json(path, data, indent=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            indent=indent,
            ensure_ascii=False,
            separators=(",", ":") if indent is None else None,
        )


def decode_png(texture, label):
    raw = texture["source"]
    png = base64.b64decode(raw.split(",", 1)[1])
    if png[:8] != b"\x89PNG\r\n\x1a\n":
        raise SystemExit(f"{label}: текстура не является валидным PNG")
    width, height = struct.unpack(">II", png[16:24])
    return png, width, height


def collect_visible_uuids(nodes, source, parent_visible=True):
    """Собирает UUID всех элементов в видимых группах outliner и проверяет отсутствие поворотов групп."""
    visible = set()
    for node in nodes:
        if isinstance(node, str):
            if parent_visible:
                visible.add(node)
        elif isinstance(node, dict):
            node_vis = (
                parent_visible
                and node.get("visibility", True) is not False
                and node.get("export", True) is not False
            )
            if node_vis:
                rot = node.get("rotation")
                if rot and any(abs(float(v)) > 1e-6 for v in rot):
                    raise SystemExit(
                        f"{source}: группа «{node.get('name')}» имеет поворот {rot}; "
                        f"в java_block повороты должны быть на кубах"
                    )
            visible.update(collect_visible_uuids(node.get("children", []), source, node_vis))
    return visible


def validate_rotation(rotation, origin, source, cube_name):
    if not rotation or not any(abs(float(v)) > 1e-6 for v in rotation):
        return None
    axes = [i for i in range(3) if abs(float(rotation[i])) > 1e-6]
    if len(axes) > 1:
        raise SystemExit(
            f"{source}: куб «{cube_name}» повёрнут по нескольким осям {rotation} "
            f"(клиент 1.21.11 поддерживает поворот только по одной оси)"
        )
    axis_idx = axes[0]
    angle = float(rotation[axis_idx])
    matched = None
    for allowed in ALLOWED_ANGLES:
        if abs(angle - allowed) < 1e-6:
            matched = allowed
            break
    if matched is None:
        raise SystemExit(
            f"{source}: куб «{cube_name}» имеет недопустимый угол поворота {angle} "
            f"(разрешены только {ALLOWED_ANGLES})"
        )
    return {
        "angle": int(matched) if matched.is_integer() else matched,
        "axis": "xyz"[axis_idx],
        "origin": [r(v) for v in origin],
    }


def is_face_occluded(elem, face, others, self_idx):
    """Возвращает True, если грань неповёрнутого куба на 100% закрыта другим неповёрнутым кубом."""
    if "rotation" in elem:
        return False
    x1, y1, z1 = elem["from"]
    x2, y2, z2 = elem["to"]
    eps = OCCLUSION_EPS
    for idx, other in enumerate(others):
        if idx == self_idx or "rotation" in other:
            continue
        ox1, oy1, oz1 = other["from"]
        ox2, oy2, oz2 = other["to"]
        if face == "north":
            if oz1 <= z1 + eps and oz2 >= z1 - eps and ox1 <= x1 + eps and ox2 >= x2 - eps and oy1 <= y1 + eps and oy2 >= y2 - eps:
                return True
        elif face == "south":
            if oz1 <= z2 + eps and oz2 >= z2 - eps and ox1 <= x1 + eps and ox2 >= x2 - eps and oy1 <= y1 + eps and oy2 >= y2 - eps:
                return True
        elif face == "west":
            if ox1 <= x1 + eps and ox2 >= x1 - eps and oy1 <= y1 + eps and oy2 >= y2 - eps and oz1 <= z1 + eps and oz2 >= z2 - eps:
                return True
        elif face == "east":
            if ox1 <= x2 + eps and ox2 >= x2 - eps and oy1 <= y1 + eps and oy2 >= y2 - eps and oz1 <= z1 + eps and oz2 >= z2 - eps:
                return True
        elif face == "down":
            if oy1 <= y1 + eps and oy2 >= y1 - eps and ox1 <= x1 + eps and ox2 >= x2 - eps and oz1 <= z1 + eps and oz2 >= z2 - eps:
                return True
        elif face == "up":
            if oy1 <= y2 + eps and oy2 >= y2 - eps and ox1 <= x1 + eps and ox2 >= x2 - eps and oz1 <= z1 + eps and oz2 >= z2 - eps:
                return True
    return False


def cull_occluded_faces(elements):
    """Удаляет внутренние грани, полностью перекрытые соседними кубами (без визуальных потерь)."""
    removed = 0
    cleaned = []
    for idx, elem in enumerate(elements):
        kept_faces = {}
        for face, data in elem["faces"].items():
            if is_face_occluded(elem, face, elements, idx):
                removed += 1
                continue
            kept_faces[face] = data
        if kept_faces:
            new_elem = dict(elem)
            new_elem["faces"] = kept_faces
            cleaned.append(new_elem)
    return cleaned, removed


def check_budget(item_code, cube_count, face_count, max_tex_dim):
    violations = []
    if cube_count > MAX_CUBES:
        violations.append(f"кубов {cube_count} > {MAX_CUBES}")
    if face_count > MAX_FACES:
        violations.append(f"граней {face_count} > {MAX_FACES}")
    if max_tex_dim > MAX_TEXTURE_SIZE:
        violations.append(f"текстура {max_tex_dim}px > {MAX_TEXTURE_SIZE}px")
    if not violations:
        return
    msg = f"{item_code}: превышен бюджет производительности ({', '.join(violations)})"
    if STRICT_BUDGET:
        raise SystemExit(msg)
    print(f"  WARN: {msg}", file=sys.stderr)


def convert(item_code, filename):
    source_path = os.path.join(HERE, filename)
    with open(source_path, encoding="utf-8") as file:
        model = json.load(file)

    if model.get("meta", {}).get("model_format") != "java_block":
        raise SystemExit(f"{filename}: ожидалась модель в формате java_block")

    res = model.get("resolution") or {}
    res_w = float(res.get("width", 16))
    res_h = float(res.get("height", 16))
    if res_w <= 0 or res_h <= 0:
        raise SystemExit(f"{filename}: некорректное разрешение текстуры {res}")

    raw_textures = model.get("textures") or []
    if not raw_textures:
        raise SystemExit(f"{filename}: в модели нет текстур")

    tex_dir = os.path.join(ASSETS, "textures", "item", "cosmetic", item_code)
    os.makedirs(tex_dir, exist_ok=True)

    textures = {}
    tex_uv_dims = {}
    max_tex_dim = 0
    for index, texture in enumerate(raw_textures):
        png, png_w, png_h = decode_png(texture, f"{filename}[{index}]")
        max_tex_dim = max(max_tex_dim, png_w, png_h)
        with open(os.path.join(tex_dir, f"{index}.png"), "wb") as file:
            file.write(png)
        textures[str(index)] = f"{NAMESPACE}:item/cosmetic/{item_code}/{index}"
        uv_w = float(texture.get("uv_width") or res_w)
        uv_h = float(texture.get("uv_height") or res_h)
        tex_uv_dims[index] = (uv_w, uv_h)
    textures["particle"] = textures["0"]

    visible_uuids = None
    if model.get("outliner"):
        visible_uuids = collect_visible_uuids(model["outliner"], filename)

    elements = []
    for elem in model.get("elements", []):
        if elem.get("type", "cube") != "cube":
            continue
        if elem.get("export", True) is False or elem.get("visibility", True) is False:
            continue
        if visible_uuids is not None and elem.get("uuid") not in visible_uuids:
            continue

        cube_name = elem.get("name", "<unnamed>")
        frm = [r(v) for v in elem["from"]]
        to = [r(v) for v in elem["to"]]
        for value in frm + to:
            if value < -16.0 or value > 32.0:
                raise SystemExit(
                    f"{filename}: куб «{cube_name}» вышел за пределы [-16, 32]: from={frm}, to={to}"
                )

        out = {"from": frm, "to": to, "faces": {}}
        if elem.get("shade") is False:
            out["shade"] = False
        if elem.get("light_emission"):
            out["light_emission"] = elem["light_emission"]

        rot = validate_rotation(elem.get("rotation"), elem.get("origin", [0, 0, 0]), filename, cube_name)
        if rot:
            out["rotation"] = rot

        for face, data in elem.get("faces", {}).items():
            tex_idx = data.get("texture")
            if tex_idx is None:
                continue
            if tex_idx not in tex_uv_dims:
                raise SystemExit(f"{filename}: куб «{cube_name}», грань {face}: неизвестная текстура #{tex_idx}")
            uv_w, uv_h = tex_uv_dims[tex_idx]
            converted = {key: data[key] for key in FACE_KEYS if key in data}
            if "uv" in data:
                uv = data["uv"]
                scaled = [
                    r(uv[0] * 16.0 / uv_w),
                    r(uv[1] * 16.0 / uv_h),
                    r(uv[2] * 16.0 / uv_w),
                    r(uv[3] * 16.0 / uv_h),
                ]
                for coord in scaled:
                    if coord < -1e-4 or coord > 16.0 + 1e-4:
                        raise SystemExit(
                            f"{filename}: куб «{cube_name}», грань {face}: UV вышел за [0, 16]: {uv} -> {scaled}"
                        )
                converted["uv"] = [max(0.0, min(16.0, c)) for c in scaled]
            converted["texture"] = f"#{tex_idx}"
            out["faces"][face] = converted

        if out["faces"]:
            elements.append(out)

    if not elements:
        raise SystemExit(f"{filename}: после фильтрации не осталось ни одного куба")

    elements, culled_faces = cull_occluded_faces(elements)
    face_count = sum(len(e["faces"]) for e in elements)
    check_budget(item_code, len(elements), face_count, max_tex_dim)

    raw_display = model.get("display") or {}
    display = {key: raw_display[key] for key in VALID_DISPLAY_KEYS if key in raw_display}

    model_json = {"textures": textures, "elements": elements}
    if display:
        model_json["display"] = display

    model_path = os.path.join(ASSETS, "models", "item", "cosmetic", f"{item_code}.json")
    write_json(model_path, model_json)

    item_path = os.path.join(ASSETS, "items", "cosmetic", f"{item_code}.json")
    write_json(
        item_path,
        {"model": {"type": "minecraft:model", "model": f"{NAMESPACE}:item/cosmetic/{item_code}"}},
        indent=2,
    )
    print(
        f"  {item_code}: {len(elements)} кубов, {face_count} граней "
        f"(вырезано скрытых: {culled_faces}), {len(raw_textures)} текстур (max {max_tex_dim}px)"
    )


def main():
    if os.path.isdir(ASSETS_ROOT):
        shutil.rmtree(ASSETS_ROOT)
    for item_code, filename in MODELS.items():
        convert(item_code, filename)
    print("Готово:", ASSETS)


if __name__ == "__main__":
    main()
