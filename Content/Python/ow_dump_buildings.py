# -*- coding: utf-8 -*-
"""把关卡里现有的方块楼导出成 JSON（位置/尺寸/朝向），供建筑网格生成器使用。"""
import json
import unreal

OUT = r"D:\_workspace\_scratch\buildings.json"
MAP = "/Game/OpenWorld/Maps/L_OW_World"

les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.load_level(MAP)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

rows = []
for a in eas.get_all_level_actors():
    if not isinstance(a, unreal.StaticMeshActor):
        continue
    lb = a.get_actor_label()
    if not (lb.startswith("OW_Boot_Bldg_") or lb.startswith("OW_New_")):
        continue
    if lb.startswith("OW_New_") and not lb.endswith("_Body"):
        continue
    o = a.get_actor_location()
    r = a.get_actor_rotation()
    s = a.get_actor_scale3d()
    rows.append({
        "label": lb,
        "x": o.x, "y": o.y, "z": o.z,
        "yaw": r.yaw,
        "w": s.x * 100.0, "d": s.y * 100.0, "h": s.z * 100.0,   # cm
    })

with open(OUT, "w", encoding="utf-8") as f:
    json.dump(rows, f, ensure_ascii=False, indent=1)
print("BUILDINGS %d -> %s" % (len(rows), OUT))
