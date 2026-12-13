# -*- coding: utf-8 -*-
"""
OW 世界引导 —— 让关卡从"43 个空点"变成"能进去走一圈的世界"。

做四件事：
  1. 铺一张 7 km 的地面（带碰撞）
  2. 加末日天色：方向光 + 天光 + 大气 + 灰雾
  3. 把 27 个地标立成看得见的柱子（可过夜的更粗更高）
  4. 放出生点，PIE 就能进去

不做的：不改已有锚点、不碰 /Game/ZombieSurvival、不建防守物。
重复跑安全：所有本脚本生成的 Actor 都带 OW.Boot. 前缀标签，先清后建。

跑法：
  UnrealEditor-Cmd.exe <uproject> -run=pythonscript --script=<this> -unattended -nosplash -nullrhi -DDC-ForceMemoryCache
"""

import csv
import unreal

MAP_PATH = "/Game/OpenWorld/Maps/L_OW_World"
LAYOUT = r"D:/_workspace/ue_pro/ue_01/我的项目/Docs/DataTables/OW_WorldLayout.csv"
OUT = r"D:/_workspace/_scratch/bootstrap_report.txt"

MESH_PLANE = "/Engine/BasicShapes/Plane.Plane"
MESH_CYL = "/Engine/BasicShapes/Cylinder.Cylinder"
MESH_CUBE = "/Engine/BasicShapes/Cube.Cube"
MAT_BASIC = "/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"

report = []


def log(m):
    report.append(str(m))


def sub_actors():
    return unreal.get_editor_subsystem(unreal.EditorActorSubsystem)


def clear_boot():
    n = 0
    for a in list(sub_actors().get_all_level_actors()):
        try:
            if any(str(t).startswith("OW.Boot.") for t in a.tags):
                sub_actors().destroy_actor(a)
                n += 1
        except Exception:
            pass
    log("清理旧引导物 %d 个" % n)


def spawn(cls, label, loc, rot, tags):
    a = sub_actors().spawn_actor_from_class(cls, loc, rot)
    if a is None:
        log("SPAWN FAIL %s" % label)
        return None
    a.set_actor_label(label)
    try:
        a.set_editor_property("tags", tags)
    except Exception:
        pass
    return a


def spawn_mesh(label, mesh_path, loc, scale, tags, yaw=0.0):
    a = spawn(unreal.StaticMeshActor, label, loc, unreal.Rotator(0.0, yaw, 0.0), tags)
    if a is None:
        return None
    try:
        comp = a.get_editor_property("static_mesh_component")
        comp.set_editor_property("static_mesh", unreal.load_asset(mesh_path))
        comp.set_material(0, unreal.load_asset(MAT_BASIC))
        a.set_actor_scale3d(unreal.Vector(scale[0], scale[1], scale[2]))
    except Exception as exc:
        log("mesh setup fail %s: %s" % (label, exc))
    return a


def read_layout():
    with open(LAYOUT, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.reader(fh))
    head = rows[0]
    return [dict(zip(head, r)) for r in rows[1:] if any(c.strip() for c in r)]


def main():
    log("======== OW 世界引导 开始 ========")

    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if unreal.EditorAssetLibrary.does_asset_exist(MAP_PATH):
        les.load_level(MAP_PATH)
        log("已加载 " + MAP_PATH)
    else:
        log("ERR 关卡不存在，先跑 ow_worldgen.py")
        return

    clear_boot()

    # ---- 1. 地面：7 km 见方，中心对齐世界包围盒 ----
    spawn_mesh("OW_Boot_Ground", MESH_PLANE, unreal.Vector(64000.0, 130000.0, 0.0),
               (7000.0, 7000.0, 1.0), ["OW.Boot.Ground"])
    log("地面 7km × 7km @ (640, 1300) m")

    # ---- 2. 天色 ----
    dl = spawn(unreal.DirectionalLight, "OW_Boot_Sun",
               unreal.Vector(0.0, 0.0, 400000.0), unreal.Rotator(-38.0, 35.0, 0.0),
               ["OW.Boot.Light"])
    if dl:
        try:
            comp = dl.get_editor_property("light_component")
            comp.set_mobility(unreal.ComponentMobility.MOVABLE)
            comp.set_intensity(3.0)
        except Exception as exc:
            log("sun setup: %s" % exc)

    sl = spawn(unreal.SkyLight, "OW_Boot_Sky",
               unreal.Vector(0.0, 0.0, 300000.0), unreal.Rotator(0.0, 0.0, 0.0),
               ["OW.Boot.Light"])
    if sl:
        try:
            comp = sl.get_editor_property("light_component")
            comp.set_mobility(unreal.ComponentMobility.MOVABLE)
            comp.set_intensity(0.6)
        except Exception as exc:
            log("sky setup: %s" % exc)

    spawn(unreal.SkyAtmosphere, "OW_Boot_Atmosphere",
          unreal.Vector(0.0, 0.0, 0.0), unreal.Rotator(0.0, 0.0, 0.0), ["OW.Boot.Light"])

    fog = spawn(unreal.ExponentialHeightFog, "OW_Boot_Fog",
                unreal.Vector(0.0, 0.0, 5000.0), unreal.Rotator(0.0, 0.0, 0.0),
                ["OW.Boot.Light"])
    if fog:
        try:
            comp = fog.get_editor_property("component")
            comp.set_editor_property("fog_density", 0.02)
            comp.set_editor_property("fog_height_falloff", 0.15)
        except Exception as exc:
            log("fog setup: %s" % exc)

    # ---- 3. 出生点：R04 起点 ----
    spawn(unreal.PlayerStart, "OW_Boot_Start", unreal.Vector(0.0, 0.0, 300.0),
          unreal.Rotator(0.0, 90.0, 0.0), ["OW.Boot.Start"])
    log("出生点 (0,0,3m) 朝向 +Y")

    # ---- 4. 地标立柱 ----
    rows = read_layout()
    shelters = others = 0
    for r in rows:
        rid = r["RowId"].strip()
        if r["Kind"] == "DistrictCenter":
            # 区中心：一块 120m 见方的地台
            spawn_mesh("OW_Boot_Pad_" + r["DistrictId"].strip(), MESH_CUBE,
                       unreal.Vector(float(r["WorldX"]), float(r["WorldY"]),
                                     float(r["WorldZ"]) + 50.0),
                       (120.0, 120.0, 0.5), ["OW.Boot.Pad"])
            continue

        x = float(r["WorldX"]); y = float(r["WorldY"]); z = float(r["WorldZ"])
        can = str(r["CanShelter"]).strip().lower() == "true"
        if can:
            # 可过夜：细高柱，30 m
            h = 30.0
            spawn_mesh("OW_Boot_Mark_" + rid, MESH_CYL,
                       unreal.Vector(x, y, z + h * 100.0 / 2.0),
                       (2.5, 2.5, h * 100.0 / 100.0), ["OW.Boot.Mark", "OW.Shelter"])
            shelters += 1
        else:
            # 纯搜刮点：矮粗墩，12 m
            h = 12.0
            spawn_mesh("OW_Boot_Mark_" + rid, MESH_CUBE,
                       unreal.Vector(x, y, z + h * 100.0 / 2.0),
                       (4.0, 4.0, h * 100.0 / 100.0), ["OW.Boot.Mark", "OW.LootOnly"])
            others += 1

    log("区地台 8 / 可过夜柱 %d / 搜刮墩 %d" % (shelters, others))

    ok = unreal.EditorLoadingAndSavingUtils.save_current_level()
    log("保存关卡: %s" % ok)
    log("======== 完成 ========")

    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(report))


main()
