# -*- coding: utf-8 -*-
"""街道道具：导入 Scripts/ow/assets/out 里的 Sculta 道具，并按建筑分布摆到街上。

流程（幂等）：
  1. 导入 14 件道具 GLB 到 /Game/OpenWorld/Meshes/Props（保留 GLB 自带 PBR 材质）
  2. 每件加一个简单盒体碰撞
  3. 删掉旧的 OW_Prop_* 物件，按"每栋楼周边"规则重新摆放（带占位检测，不塞进楼里）
  4. 保存关卡

用法（编辑期）：
  UnrealEditor-Cmd.exe <uproject> -ExecutePythonScript=<本文件> -nosplash -RenderOffScreen -unattended -stdout
"""
import json
import math
import os
import random
import unreal

MAP = "/Game/OpenWorld/Maps/L_OW_World"
SRC_DIR = r"D:\_workspace\ue_pro\ue_01\我的项目\Scripts\ow\assets\out"
BLDG_INDEX = r"D:\_workspace\ue_pro\ue_01\我的项目\Scripts\ow\assets\bldg\bldg_index.json"
DEST = "/Game/OpenWorld/Meshes/Props"
REPORT = r"D:\_workspace\_scratch\props_setup_report.txt"

TOOLS = unreal.AssetToolsHelpers.get_asset_tools()
ESML = unreal.EditorStaticMeshLibrary

# 名称 -> (碰撞半径 cm, 是否摆放)
PROPS = {
    "SM_OW_Container_WoodCrate": (60, True),
    "SM_OW_Container_AmmoBox": (40, True),
    "SM_OW_Prop_OilDrum": (50, True),
    "SM_OW_Barricade_Spike": (150, True),
    "SM_OW_Defense_Sandbag": (160, True),
    "SM_OW_Prop_JerseyBarrier": (130, True),
    "SM_OW_Prop_Container": (330, True),
    "SM_OW_Prop_StreetLamp": (40, True),
    "SM_OW_Prop_FireHydrant": (35, True),
    "SM_OW_Arch_WallWindow": (200, False),
    "SM_OW_Weapon_Crowbar": (40, False),
    "SM_OW_Weapon_FireAxe": (40, False),
    "SM_OW_Weapon_PipeSpear": (40, False),
    "SM_OW_Weapon_SpikedClub": (40, False),
}

lines = []


def log(m):
    lines.append(str(m))
    print(m)


def import_prop(name):
    folder = "%s/%s" % (DEST, name)
    for p in unreal.EditorAssetLibrary.list_assets(folder, recursive=True):
        a = unreal.load_asset(p.split(".")[0])
        if a and a.get_class().get_name() == "StaticMesh":
            return a
    src = os.path.join(SRC_DIR, name + ".glb")
    if not os.path.exists(src):
        log("缺少源文件 " + src)
        return None
    t = unreal.AssetImportTask()
    t.filename = src
    t.destination_path = DEST
    t.automated = True
    t.replace_existing = True
    t.save = True
    TOOLS.import_asset_tasks([t])
    for p in unreal.EditorAssetLibrary.list_assets(folder, recursive=True):
        a = unreal.load_asset(p.split(".")[0])
        if a and a.get_class().get_name() == "StaticMesh":
            return a
    log("导入失败 " + name)
    return None


def main():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    les.load_level(MAP)
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

    meshes = {}
    for name in PROPS:
        m = import_prop(name)
        if not m:
            continue
        try:
            ESML.remove_collisions(m)
            ESML.add_simple_collisions(m, unreal.ScriptingCollisionShapeType.BOX)
            unreal.EditorAssetLibrary.save_loaded_asset(m)
        except Exception as e:
            log("碰撞设置失败 %s: %r" % (name, e))
        meshes[name] = m
    log("导入道具 %d/%d" % (len(meshes), len(PROPS)))

    # 清掉上一轮的道具
    removed = 0
    for a in list(eas.get_all_level_actors()):
        if a.get_actor_label().startswith("OW_Prop_"):
            eas.destroy_actor(a)
            removed += 1
    log("清理旧道具 %d 个" % removed)

    # 占位：现有物件（排除楼和地面）
    occupied = []
    for a in eas.get_all_level_actors():
        lb = a.get_actor_label()
        if lb.startswith("OW_City_") or lb.startswith("OW_Boot_Ground"):
            continue
        try:
            org, ext = a.get_actor_bounds(False)
        except Exception:
            continue
        r = max(ext.x, ext.y)
        if r <= 0 or r > 4000:
            continue
        occupied.append((org.x, org.y, r + 60))

    with open(BLDG_INDEX, "r", encoding="utf-8") as f:
        index = json.load(f)

    def inside_any_building(x, y, pad):
        for b in index:
            dx = x - b["x"]
            dy = y - b["y"]
            a = math.radians(-b["yaw"])
            lx = dx * math.cos(a) - dy * math.sin(a)
            ly = dx * math.sin(a) + dy * math.cos(a)
            if abs(lx) < b["w"] * 0.5 + pad and abs(ly) < b["d"] * 0.5 + pad:
                return True
        return False

    def free(x, y, r):
        if inside_any_building(x, y, min(r, 140)):
            return False
        for ox, oy, orad in occupied:
            if (x - ox) ** 2 + (y - oy) ** 2 < (r + orad) ** 2:
                return False
        return True

    spawned = 0
    rejected = 0

    def place(b, name, lx, ly, lyaw):
        nonlocal spawned, rejected
        if name not in meshes:
            return False
        rad = PROPS[name][0]
        a = math.radians(b["yaw"])
        wx = b["x"] + lx * math.cos(a) - ly * math.sin(a)
        wy = b["y"] + lx * math.sin(a) + ly * math.cos(a)
        if not free(wx, wy, rad):
            rejected += 1
            return False
        act = eas.spawn_actor_from_class(
            unreal.StaticMeshActor, unreal.Vector(wx, wy, 0.0),
            unreal.Rotator(0.0, 0.0, b["yaw"] + lyaw))
        if act is None:
            return False
        act.static_mesh_component.set_static_mesh(meshes[name])
        act.set_actor_label("OW_Prop_%03d_%s" % (b["idx"], name.replace("SM_OW_", "")))
        try:
            act.set_editor_property("tags", ["OW.Prop"])
        except Exception:
            pass
        occupied.append((wx, wy, rad))
        spawned += 1
        return True

    for b in index:
        rng = random.Random(7919 * (b["idx"] + 1))
        hw = b["w"] * 0.5
        hd = b["d"] * 0.5
        tall = b["h"] >= 1000

        # 路灯：前右角，灯臂朝街（-Y）
        if tall:
            place(b, "SM_OW_Prop_StreetLamp", hw + 110, -hd - 170, -90.0)
        # 消防栓：前左角
        if rng.random() < 0.35:
            place(b, "SM_OW_Prop_FireHydrant", -hw - 70, -hd - 100, rng.choice([0.0, 90.0]))
        # 后巷：木箱堆
        if rng.random() < 0.45:
            bx = -hw * 0.35 + rng.uniform(-80, 80)
            by = hd + 130
            for k in range(rng.randint(2, 4)):
                place(b, "SM_OW_Container_WoodCrate",
                      bx + k * 75 + rng.uniform(-12, 12), by + rng.uniform(-25, 25),
                      rng.uniform(-25, 25))
            if rng.random() < 0.6:
                place(b, "SM_OW_Container_AmmoBox", bx - 95, by + 20, rng.uniform(-40, 40))
        # 后巷：油桶
        if rng.random() < 0.35:
            ox = hw * 0.45
            oy = hd + 110
            for k in range(rng.randint(1, 3)):
                place(b, "SM_OW_Prop_OilDrum", ox + k * 72, oy + rng.uniform(-20, 20),
                      rng.uniform(0, 360))
        # 门前：隔离墩
        if rng.random() < 0.32:
            for k in (-1, 1):
                place(b, "SM_OW_Prop_JerseyBarrier", k * 135, -hd - 320, rng.uniform(-10, 10))
        # 侧墙：沙袋工事
        if rng.random() < 0.25:
            place(b, "SM_OW_Defense_Sandbag", hw + 170, rng.uniform(-hd * 0.5, hd * 0.5), 90.0)
        # 尖刺路障
        if rng.random() < 0.18:
            place(b, "SM_OW_Barricade_Spike", -hw * 0.5, -hd - 420, rng.uniform(-15, 15))
        # 集装箱：只给大一点的楼
        if b["w"] >= 1600 and rng.random() < 0.22:
            place(b, "SM_OW_Prop_Container", hw * 0.15, hd + 150, 0.0)

    ok = unreal.EditorLoadingAndSavingUtils.save_current_level()
    log("摆放道具 %d 个，被占位拒绝 %d 次，关卡保存=%s" % (spawned, rejected, ok))


try:
    main()
except Exception as e:
    import traceback
    log("脚本异常: %r\n%s" % (e, traceback.format_exc()))

try:
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
except Exception:
    pass
