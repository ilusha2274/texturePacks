#!/usr/bin/env python3
"""Конвертирует все 3D-модели режима «Маньяк» из Blockbench (.bbmodel) в Java-формат ресурспака.

Запуск: python3 -I build_3d_models.py  (из папки texture-packs/maniac/, без аргументов).

Что собирается:
- Головы 3 маньяков (3D-шлемы + иконки меню выбора):
    bbmodels/butcher_head.bbmodel -> hypetrain:maniac/model/butcher_head (+ icon_butcher)
    bbmodels/phantom_head.bbmodel -> hypetrain:maniac/model/phantom_head (+ icon_phantom)
    maniac.bbmodel (hi_head)      -> hypetrain:maniac/model/ghost_head   (+ icon_ghost)
- Оружие 3 маньяков:
    bbmodels/weapon_butcher.bbmodel -> hypetrain:maniac/weapon_butcher
    bbmodels/weapon_phantom.bbmodel -> hypetrain:maniac/weapon_phantom
    bbmodels/weapon_ghost.bbmodel   -> hypetrain:maniac/weapon_ghost
- Ловушки 3 маньяков (только видимая группа placed):
    bbmodels/trap_butcher.bbmodel -> hypetrain:maniac/trap_butcher
    bbmodels/trap_phantom.bbmodel -> hypetrain:maniac/trap_phantom
    bbmodels/trap_ghost.bbmodel   -> hypetrain:maniac/trap_ghost
- 3D-предметы выживших (на земле и в руках; для medkit/adrenaline/fuel/gas_wrench в GUI
  оставляется плоская 2D-иконка, если она есть в textures/item/maniac/<id>.png):
    adrenaline, medkit, fuel, bandage, sword (бита), gas_wrench, wire_cutters.
"""
import base64
import json
import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
BBMODELS = os.path.join(HERE, "bbmodels")
ASSETS = os.path.join(HERE, "assets", "hypetrain")
FLAT_TEXTURES = os.path.join(ASSETS, "textures", "item", "maniac")

FACE_KEYS = ("rotation", "cullface", "tintindex")

# Параметры вчерашней модели Призрака (maniac.bbmodel, группа hi_head).
GHOST_SOURCE = os.path.join(HERE, "maniac.bbmodel")
GHOST_HEAD_CENTER = (0.0, 37.325, -0.15)
GHOST_HEAD_DISPLAY_SCALE = 1.76

# Предметы выживших, для которых в слоте инвентаря (gui) оставляем плоскую 2D-иконку.
# Для gas_wrench, sword, bandage, wire_cutters, shotgun, crossbow используем 3D-модель и в GUI.
GUI_2D_ITEMS = {"adrenaline", "medkit", "fuel"}

SURVIVOR_3D_ITEMS = [
    "adrenaline",
    "medkit",
    "fuel",
    "bandage",
    "sword",
    "gas_wrench",
    "wire_cutters",
    "shotgun",
    "crossbow",
]

# Переопределения display для моделей с некорректным или отсутствующим положением в руке/GUI.
TRAP_DISPLAY_OVERRIDES = {
    "gui": {"rotation": [55, 25, 0], "translation": [0, 3.5, 0], "scale": [0.8, 0.8, 0.8]},
    "firstperson_righthand": {"rotation": [25, 35, 0], "translation": [0, 4.5, 0], "scale": [0.55, 0.55, 0.55]},
    "firstperson_lefthand": {"rotation": [25, 35, 0], "translation": [0, 4.5, 0], "scale": [0.55, 0.55, 0.55]},
    "thirdperson_righthand": {"rotation": [50, 35, 0], "translation": [0, 3.5, 1.5], "scale": [0.45, 0.45, 0.45]},
    "thirdperson_lefthand": {"rotation": [50, 35, 0], "translation": [0, 3.5, 1.5], "scale": [0.45, 0.45, 0.45]},
}

ITEM_DISPLAY_OVERRIDES = {
    # В adrenaline.bbmodel шприц в firstperson не был перевёрнут на 180° (в отличие от thirdperson).
    "adrenaline": {
        "firstperson_righthand": {"rotation": [0, 0, 165], "translation": [2.5, 1, 0]},
        "firstperson_lefthand": {"rotation": [0, 0, 165], "translation": [2.5, 1, 0]},
    },
    # Арбалет — заряженный Material.CROSSBOW: клиент применяет свою позу руки (CROSSBOW_HOLD и
    # поворот от 1-го лица), поэтому display совмещён с матрицами ванильного minecraft:item/crossbow.json.
    "crossbow": {
        "thirdperson_righthand": {"rotation": [0, 75, 0], "translation": [2, 0.1, -3], "scale": [0.9, 0.9, 0.9]},
        "thirdperson_lefthand": {"rotation": [0, -105, 0], "translation": [2, 0.1, -3], "scale": [0.9, 0.9, 0.9]},
        "firstperson_righthand": {"rotation": [3, 91, 0], "translation": [4.2, 2.8, 1.3], "scale": [0.72, 0.72, 0.72]},
        "firstperson_lefthand": {"rotation": [3, -89, 0], "translation": [4.2, 2.8, 1.3], "scale": [0.72, 0.72, 0.72]},
    },
}

MANIAC_WEAPONS = ["weapon_butcher", "weapon_phantom", "weapon_ghost"]
MANIAC_TRAPS = ["trap_butcher", "trap_phantom", "trap_ghost"]
MANIAC_EFFECTS = ["phantom_orb"]


def r(value):
    return round(float(value), 4)


def write_json(path, data, indent=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, indent=indent, ensure_ascii=False,
                  separators=(",", ":") if indent is None else None)


def decode_png(texture, label):
    raw = texture["source"]
    png = base64.b64decode(raw.split(",", 1)[1])
    if png[:8] != b"\x89PNG\r\n\x1a\n":
        raise SystemExit(f"{label}: текстура не PNG")
    return png


def collect_visible_uuids(nodes, parent_visible=True):
    """Собирает UUID всех элементов, лежащих в видимых группах outliner."""
    visible = set()
    for node in nodes:
        if isinstance(node, str):
            if parent_visible:
                visible.add(node)
        elif isinstance(node, dict):
            node_vis = parent_visible and node.get("visibility", True) is not False
            visible.update(collect_visible_uuids(node.get("children", []), node_vis))
    return visible


def build_rotation(rotation, origin, shift=(0.0, 0.0, 0.0)):
    if not rotation or not any(rotation):
        return None
    rot_origin = [r(origin[i] + shift[i]) for i in range(3)]
    axes = [i for i in range(3) if rotation[i]]
    if len(axes) == 1:
        return {"angle": r(rotation[axes[0]]), "axis": "xyz"[axes[0]], "origin": rot_origin}
    return {"origin": rot_origin, "x": r(rotation[0]), "y": r(rotation[1]), "z": r(rotation[2])}


def convert_java_bbmodel(source_path, model_rel_path, tex_rel_dir, filter_visible=True, display_overrides=None):
    """Конвертирует Blockbench java_block модель в Java JSON + PNG текстуры."""
    with open(source_path, encoding="utf-8") as file:
        model = json.load(file)
    if model.get("meta", {}).get("model_format") != "java_block":
        raise SystemExit(f"{source_path}: ожидался формат java_block")

    res = model.get("resolution", {"width": 16, "height": 16})
    res_w = float(res.get("width", 16))
    res_h = float(res.get("height", 16))

    # Определяем, нужно ли масштабировать UV (в моделях с resolution 256/512 UV лежат в 0..res).
    max_uv = 0.0
    for elem in model.get("elements", []):
        for face in elem.get("faces", {}).values():
            uv = face.get("uv")
            if uv:
                max_uv = max(max_uv, max(uv))
    uv_scale_x = 16.0 / res_w if (res_w > 16.0 and max_uv > 16.0) else 1.0
    uv_scale_y = 16.0 / res_h if (res_h > 16.0 and max_uv > 16.0) else 1.0

    visible_uuids = None
    if filter_visible and model.get("outliner"):
        visible_uuids = collect_visible_uuids(model["outliner"])

    # Записываем текстуры и строим карту #index -> texture_id.
    tex_dir = os.path.join(ASSETS, "textures", "item", *tex_rel_dir.split("/"))
    if os.path.isdir(tex_dir):
        shutil.rmtree(tex_dir)
    os.makedirs(tex_dir, exist_ok=True)

    textures = {}
    for index, texture in enumerate(model.get("textures", [])):
        png = decode_png(texture, f"{os.path.basename(source_path)}[{index}]")
        with open(os.path.join(tex_dir, f"{index}.png"), "wb") as file:
            file.write(png)
        textures[str(index)] = f"hypetrain:item/{tex_rel_dir}/{index}"
    if "0" in textures:
        textures["particle"] = textures["0"]

    elements = []
    for elem in model.get("elements", []):
        if elem.get("type", "cube") != "cube":
            continue
        if elem.get("export", True) is False or elem.get("visibility", True) is False:
            continue
        if visible_uuids is not None and elem.get("uuid") not in visible_uuids:
            continue

        frm = [r(v) for v in elem["from"]]
        to = [r(v) for v in elem["to"]]
        for value in frm + to:
            if value < -16.0 or value > 32.0:
                raise SystemExit(f"{source_path}: куб «{elem.get('name')}» вылез за -16..32: {frm} {to}")

        out = {"from": frm, "to": to, "faces": {}}
        if elem.get("shade") is False:
            out["shade"] = False
        if elem.get("light_emission"):
            out["light_emission"] = elem["light_emission"]

        rot = build_rotation(elem.get("rotation"), elem.get("origin", [0, 0, 0]))
        if rot:
            out["rotation"] = rot

        for face, data in elem.get("faces", {}).items():
            tex_idx = data.get("texture")
            if tex_idx is None:
                continue
            converted = {key: data[key] for key in FACE_KEYS if key in data}
            if "uv" in data:
                uv = data["uv"]
                converted["uv"] = [
                    r(max(0.0, min(16.0, uv[0] * uv_scale_x))),
                    r(max(0.0, min(16.0, uv[1] * uv_scale_y))),
                    r(max(0.0, min(16.0, uv[2] * uv_scale_x))),
                    r(max(0.0, min(16.0, uv[3] * uv_scale_y))),
                ]
            converted["texture"] = f"#{tex_idx}"
            out["faces"][face] = converted
        if out["faces"]:
            elements.append(out)

    # Убираем нестандартные ключи display, если Blockbench записал что-то лишнее, оставляя валидные.
    model_json = {"textures": textures, "elements": elements}
    display = dict(model.get("display") or {})
    if display_overrides:
        display.update(display_overrides)
    if display:
        model_json["display"] = display

    model_file = os.path.join(ASSETS, "models", "item", *(model_rel_path.split("/"))) + ".json"
    write_json(model_file, model_json)
    return len(elements), len(textures)


def build_ghost_head():
    """Конвертирует вчерашнюю голову Призрака из maniac.bbmodel (группа hi_head)."""
    with open(GHOST_SOURCE, encoding="utf-8") as file:
        model = json.load(file)
    uv_scale = 16.0 / model["resolution"]["width"]
    elements = {element["uuid"]: element for element in model["elements"]}
    groups = {}

    def walk(nodes):
        for node in nodes:
            if isinstance(node, str):
                continue
            cubes = [elements[child] for child in node["children"] if isinstance(child, str)]
            child_groups = [child["name"] for child in node["children"] if not isinstance(child, str)]
            groups[node["name"]] = {
                "origin": node["origin"],
                "rotation": node.get("rotation", [0, 0, 0]),
                "cubes": cubes,
                "children": child_groups,
            }
            walk(node["children"])

    walk(model["outliner"])

    tex_dir = os.path.join(ASSETS, "textures", "item", "maniac", "model", "ghost_head")
    os.makedirs(tex_dir, exist_ok=True)
    with open(os.path.join(tex_dir, "0.png"), "wb") as file:
        file.write(decode_png(model["textures"][0], "maniac.bbmodel"))
    texture_id = "hypetrain:item/maniac/model/ghost_head/0"

    shift = [8.0 - GHOST_HEAD_CENTER[i] for i in range(3)]
    head_cubes = []

    def collect_head(group_name, inherited_rot=None, inherited_origin=None):
        group = groups[group_name]
        rot = group["rotation"]
        origin = group["origin"]
        if any(rot):
            if inherited_rot and any(inherited_rot):
                raise SystemExit(f"Вложенные повороты групп в голове: {group_name}")
            cur_rot, cur_origin = rot, origin
        else:
            cur_rot, cur_origin = inherited_rot, inherited_origin
        for elem in group["cubes"]:
            frm = [r(elem["from"][i] + shift[i]) for i in range(3)]
            to = [r(elem["to"][i] + shift[i]) for i in range(3)]
            out = {"from": frm, "to": to, "faces": {}}
            if elem.get("shade") is False:
                out["shade"] = False
            erot = elem.get("rotation", [0, 0, 0])
            eorig = elem.get("origin", [0, 0, 0])
            if cur_rot and any(cur_rot):
                if any(erot):
                    raise SystemExit(f"У куба «{elem['name']}» и группы одновременно есть поворот")
                erot, eorig = cur_rot, cur_origin
            rot_obj = build_rotation(erot, eorig, shift)
            if rot_obj:
                out["rotation"] = rot_obj
            for face, data in elem["faces"].items():
                if data.get("texture") is None:
                    continue
                out["faces"][face] = {"uv": [r(v * uv_scale) for v in data["uv"]], "texture": "#0"}
            head_cubes.append(out)
        for child in group["children"]:
            collect_head(child, cur_rot, cur_origin)

    collect_head("hi_head")

    item_model = {
        "textures": {"0": texture_id, "particle": texture_id},
        "elements": head_cubes,
        "display": {
            "head": {
                "rotation": [0, 0, 0],
                "translation": [0, 0, 0],
                "scale": [GHOST_HEAD_DISPLAY_SCALE, GHOST_HEAD_DISPLAY_SCALE, GHOST_HEAD_DISPLAY_SCALE],
            },
            "gui": {
                "rotation": [20, 145, 0],
                "translation": [0, 0, 0],
                "scale": [1.35, 1.35, 1.35],
            },
        },
    }
    write_json(os.path.join(ASSETS, "models", "item", "maniac", "model", "ghost_head.json"), item_model)
    write_simple_item("maniac/model/ghost_head", "hypetrain:item/maniac/model/ghost_head")
    write_simple_item("maniac/icon_ghost", "hypetrain:item/maniac/model/ghost_head")
    print(f"  ghost_head: {len(head_cubes)} кубов")


def write_simple_item(item_rel_path, model_id):
    path = os.path.join(ASSETS, "items", *(item_rel_path.split("/"))) + ".json"
    write_json(path, {"model": {"type": "minecraft:model", "model": model_id}}, indent=2)


def write_gui_split_item(item_rel_path, gui_model_id, world_model_id):
    path = os.path.join(ASSETS, "items", *(item_rel_path.split("/"))) + ".json"
    write_json(path, {
        "model": {
            "type": "minecraft:select",
            "property": "minecraft:display_context",
            "cases": [{"when": "gui", "model": {"type": "minecraft:model", "model": gui_model_id}}],
            "fallback": {"type": "minecraft:model", "model": world_model_id},
        }
    }, indent=2)


def main():
    # Чистим старые сгенерированные 3D-каталоги, чтобы не оставалось хвостов.
    for rel in ("models/item/maniac/model", "models/item/maniac/3d", "items/maniac/model",
                "textures/item/maniac/model", "textures/item/maniac/3d"):
        full = os.path.join(ASSETS, *rel.split("/"))
        if os.path.isdir(full):
            shutil.rmtree(full)

    print("3D-головы маньяков:")
    for key in ("butcher", "phantom"):
        elems, texs = convert_java_bbmodel(
            os.path.join(BBMODELS, f"{key}_head.bbmodel"),
            f"maniac/model/{key}_head",
            f"maniac/model/{key}_head",
        )
        write_simple_item(f"maniac/model/{key}_head", f"hypetrain:item/maniac/model/{key}_head")
        write_simple_item(f"maniac/icon_{key}", f"hypetrain:item/maniac/model/{key}_head")
        print(f"  {key}_head: {elems} кубов, {texs} текстур")
    build_ghost_head()

    print("Оружие маньяков:")
    for item_id in MANIAC_WEAPONS:
        elems, texs = convert_java_bbmodel(
            os.path.join(BBMODELS, f"{item_id}.bbmodel"),
            f"maniac/3d/{item_id}",
            f"maniac/3d/{item_id}",
        )
        write_simple_item(f"maniac/{item_id}", f"hypetrain:item/maniac/3d/{item_id}")
        print(f"  {item_id}: {elems} кубов, {texs} текстур")

    print("Ловушки маньяков (группа placed):")
    for item_id in MANIAC_TRAPS:
        elems, texs = convert_java_bbmodel(
            os.path.join(BBMODELS, f"{item_id}.bbmodel"),
            f"maniac/3d/{item_id}",
            f"maniac/3d/{item_id}",
            filter_visible=True,
            display_overrides=TRAP_DISPLAY_OVERRIDES,
        )
        write_simple_item(f"maniac/{item_id}", f"hypetrain:item/maniac/3d/{item_id}")
        print(f"  {item_id}: {elems} кубов, {texs} текстур")

    print("Эффекты способностей маньяков:")
    for item_id in MANIAC_EFFECTS:
        elems, texs = convert_java_bbmodel(
            os.path.join(BBMODELS, f"{item_id}.bbmodel"),
            f"maniac/3d/{item_id}",
            f"maniac/3d/{item_id}",
        )
        write_simple_item(f"maniac/{item_id}", f"hypetrain:item/maniac/3d/{item_id}")
        print(f"  {item_id}: {elems} кубов, {texs} текстур")

    print("3D-предметы выживших:")
    for item_id in SURVIVOR_3D_ITEMS:
        elems, texs = convert_java_bbmodel(
            os.path.join(BBMODELS, f"{item_id}.bbmodel"),
            f"maniac/3d/{item_id}",
            f"maniac/3d/{item_id}",
            display_overrides=ITEM_DISPLAY_OVERRIDES.get(item_id),
        )
        has_flat_gui = item_id in GUI_2D_ITEMS and os.path.isfile(os.path.join(FLAT_TEXTURES, f"{item_id}.png"))
        if has_flat_gui:
            write_gui_split_item(f"maniac/{item_id}", f"hypetrain:item/maniac/{item_id}",
                                 f"hypetrain:item/maniac/3d/{item_id}")
            mode = "2D в GUI + 3D в мире/руке"
        else:
            write_simple_item(f"maniac/{item_id}", f"hypetrain:item/maniac/3d/{item_id}")
            mode = "3D везде"
        print(f"  {item_id}: {elems} кубов, {texs} текстур ({mode})")


if __name__ == "__main__":
    main()
