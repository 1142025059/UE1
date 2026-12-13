# -*- coding: utf-8 -*-
"""
OW 建筑体块 —— 把 27 个地标点变成看得见的建筑群。

每个地标生成：
  1 栋主楼（20×20 m，高 12–30 m，高度由 RowId 确定性算出）
  2 栋副楼（12×12 m，错落在 32 m 外）
  1 个楼顶信标（可过夜 = 圆柱，纯搜刮 = 方柱）

坐标全部来自 OW_WorldLayout.csv，重复跑安全（先清 OW.Boot.Bldg./Beacon）。

不做的：不做室内、不做门、不碰已有锚点和 @B 目录。
"""

import csv
import math
import unreal

MAP_PATH = "/Game/OpenWorld/Maps/L_OW_World"
LAYOUT = r"D:/_workspace/ue_pro/ue_01/我的项目/Docs/DataTables/OW_WorldLayout.csv"
OUT = r"D:/_workspace/_scratch/buildings_report.txt"

MESH_CUBE = "/Engine/BasicShapes/Cube.Cube"
MESH_CYL = "/Engine/BasicShapes/Cylinder.Cylinder"
MAT_BASIC = "/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"

report = []


def log(m):
    report.append(str(m))


def actors():
    return unreal.get_editor_subsystem(unreal.EditorActorSubsystem)


def clear(prefixes):
    n = 0
    for a in list(actors().get_all_level_actors()):
        try:
            if any(str(t).startswith(p) for t in a.tags for p in prefixes):
                actors().destroy_actor(a)
                n += 1
        except Exception:
            pass
    log("清理 %d 个旧体块" % n)


def det(s):
    h = 2166136261
    for ch in s:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return h


def box(label, x, y, z_cm, sx, sy, sz, tags, yaw=0.0):
    a = actors().spawn_actor_from_class(
        unreal.StaticMeshActor,
        unreal.Vector(x, y, z_cm),
        unreal.Rotator(0.0, yaw, 0.0))
    if a is None:
        log("SPAWN FAIL " + label)
        return None
    a.set_actor_label(label)
    try:
        a.set_editor_property("tags", tags)
        comp = a.get_editor_property("static_mesh_component")
        comp.set_editor_property("static_mesh", unreal.load_asset(MESH_CUBE))
        comp.set_material(0, unreal.load_asset(MAT_BASIC))
        a.set_actor_scale3d(unreal.Vector(sx, sy, sz))
    except Exception as exc:
        log("setup fail %s: %s" % (label, exc))
    return a


def marker(label, x, y, z_cm, kind, tags):
    mesh = MESH_CYL if kind else MESH_CUBE
    a = actors().spawn_actor_from_class(
        unreal.StaticMeshActor, unreal.Vector(x, y, z_cm), unreal.Rotator(0.0, 0.0, 0.0))
    if a is None:
        return None
    a.set_actor_label(label)
    try:
        a.set_editor_property("tags", tags)
        comp = a.get_editor_property("static_mesh_component")
        comp.set_editor_property("static_mesh", unreal.load_asset(mesh))
        comp.set_material(0, unreal.load_asset(MAT_BASIC))
        a.set_actor_scale3d(unreal.Vector(2.0, 2.0, 6.0))
    except Exception:
        pass
    return a


def read_layout():
    with open(LAYOUT, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.reader(fh))
    head = rows[0]
    return [dict(zip(head, r)) for r in rows[1:] if any(c.strip() for c in r)]


def main():
    log("======== OW 建筑体块 开始 ========")
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    les.load_level(MAP_PATH)

    clear(["OW.Boot.Bldg.", "OW.Boot.Beacon.", "OW.Boot.Mark"])

    rows = read_layout()
    main_n = sub_n = 0

    for r in rows:
        if r["Kind"] == "DistrictCenter":
            continue
        rid = r["RowId"].strip()
        x = float(r["WorldX"]); y = float(r["WorldY"])
        can = str(r["CanShelter"]).strip().lower() == "true"
        d = det(rid)

        h = 12.0 + (d % 19)          # 12..30 m
        box("OW_Boot_Bldg_%s_Main" % rid, x, y, h * 50.0, 20.0, 20.0, h,
            ["OW.Boot.Bldg", "OW.Boot.Bldg.Main"])
        main_n += 1

        for k in (1, 2):
            ang = math.radians((d >> (k * 3)) % 360)
            rad = 3200.0 + (d >> (k * 5)) % 800
            bx = x + rad * math.cos(ang)
            by = y + rad * math.sin(ang)
            h2 = 8.0 + (d >> (k * 7)) % 15
            box("OW_Boot_Bldg_%s_S%d" % (rid, k), bx, by, h2 * 50.0,
                12.0, 12.0, h2, ["OW.Boot.Bldg", "OW.Boot.Bldg.Sub"])
            sub_n += 1

        marker("OW_Boot_Beacon_%s" % rid, x, y, h * 100.0 + 300.0, can,
               ["OW.Boot.Beacon", "OW.Shelter" if can else "OW.LootOnly"])

    log("主楼 %d / 副楼 %d / 信标 %d" % (main_n, sub_n, main_n))
    ok = unreal.EditorLoadingAndSavingUtils.save_current_level()
    log("保存: %s" % ok)
    log("======== 完成 ========")
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(report))


main()
