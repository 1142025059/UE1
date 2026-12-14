# -*- coding: utf-8 -*-
"""僵尸模型升级：把关卡里的 Mannequin 僵尸换成 Quaternius 末日套件的真实僵尸模型。

每个僵尸 = 1 个身体 actor（沿用关卡里原有的 OW_Zombie_XX）+ 若干附加部件 actor
（Face / Tongue，跟身体共用一套骨骼，挂在身体下面）。

流程（幂等）：
  1. 给每种僵尸建一个"贴图 × 染色"材质 M_OW_Zombie_<Key>（补骨骼网格用法标记）
  2. 按顺序给每个僵尸分配类型：换身体网格、挂材质、清掉旧部件、生成新部件
  3. 给僵尸打上 owztype_<Key> 标签，运行时据此选动画/血量/速度
  4. 保存关卡

用法（编辑期）：
  UnrealEditor-Cmd.exe <uproject> -ExecutePythonScript=<本文件> -nosplash -RenderOffScreen -unattended -stdout
"""
import unreal

MAP = "/Game/OpenWorld/Maps/L_OW_World"
POLY = "/Game/Characters/Poly"
PKG = "/Game/OpenWorld/Materials"
REPORT = r"D:\_workspace\_scratch\zombie_setup_report.txt"
TAG_ZOMBIE = "ow_zombie"
TAG_PART = "ow_zombie_part"

TOOLS = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary

# Key -> 资源目录 / GLB 包名 / 网格（第一个是身体）/ 染色
ZTYPES = {
    "Chubby": {
        "dir": "ZombieChubby", "stem": "SM_PP_VlXjG0N8Eg_Zombie",
        "meshes": ["Zombie_Chubby", "Face", "Tongue"], "tint": (0.62, 0.82, 0.56),
    },
    "Zombie2": {
        "dir": "Zombie2", "stem": "SM_PP_22K0aSZkHV_Zombie",
        "meshes": ["Zombie_Chubby", "Face", "Tongue"], "tint": (0.66, 0.78, 0.62),
    },
    "BigArm": {
        "dir": "BigArm", "stem": "SM_PP_KaVJET0WHx_Big_arm",
        "meshes": ["BigArm"], "tint": (0.74, 0.72, 0.62),
    },
    "Half": {
        "dir": "ZombieHalf", "stem": "SM_PP_Htcsn9OrXJ_Zombie_half",
        "meshes": ["ZombieHalf"], "tint": (0.70, 0.80, 0.62),
    },
}

# 玩家角色材质（运行时由 ow_game.py 换到玩家身上）
PLAYER = {"key": "Sam", "dir": "Sam", "stem": "SM_PP_UcLErL2W37_Characters_Sam",
          "tint": (1.0, 1.0, 1.0)}

# 26 只僵尸的类型分配（循环）
ORDER = ["Chubby", "Zombie2", "Chubby", "BigArm", "Chubby", "Half",
         "Zombie2", "Chubby", "Zombie2", "Half", "Chubby", "Zombie2"]

lines = []


def log(m):
    lines.append(str(m))
    print(m)


def E(mat, cls, x, y):
    return MEL.create_material_expression(mat, cls, x, y)


def build_material(name, tex, tint):
    path = "%s/%s" % (PKG, name)
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        unreal.EditorAssetLibrary.delete_asset(path)
    mat = TOOLS.create_asset(name, PKG, unreal.Material, unreal.MaterialFactoryNew())
    if not mat:
        log("材质创建失败 " + name)
        return None
    ts = E(mat, unreal.MaterialExpressionTextureSample, -760, -120)
    ts.set_editor_property("texture", tex)
    tp = E(mat, unreal.MaterialExpressionVectorParameter, -760, 160)
    tp.set_editor_property("parameter_name", "Tint")
    tp.set_editor_property("default_value", unreal.LinearColor(tint[0], tint[1], tint[2], 1.0))
    mul = E(mat, unreal.MaterialExpressionMultiply, -380, 0)
    MEL.connect_material_expressions(ts, "RGB", mul, "A")
    MEL.connect_material_expressions(tp, "", mul, "B")
    MEL.connect_material_property(mul, "", unreal.MaterialProperty.MP_BASE_COLOR)
    r = E(mat, unreal.MaterialExpressionConstant, -380, 200)
    r.set_editor_property("r", 0.86)
    MEL.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    s = E(mat, unreal.MaterialExpressionConstant, -380, 280)
    s.set_editor_property("r", 0.12)
    MEL.connect_material_property(s, "", unreal.MaterialProperty.MP_SPECULAR)
    try:
        MEL.set_material_usage(mat, unreal.MaterialUsage.MATUSAGE_SKELETAL_MESH)
    except Exception as e:
        log("用法标记失败 %s: %r" % (name, e))
    try:
        MEL.recompile_material(mat)
    except Exception as e:
        log("材质编译警告 %s: %r" % (name, e))
    unreal.EditorAssetLibrary.save_asset(path)
    return unreal.load_asset(path)


def main():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    les.load_level(MAP)
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

    # 1) 材质 + 网格
    assets = {}
    for key, spec in ZTYPES.items():
        base = "%s/%s/%s" % (POLY, spec["dir"], spec["stem"])
        tex = unreal.load_asset("%s/Textures/base_color_texture" % base)
        if not tex:
            log("贴图缺失 %s" % base)
            continue
        mat = build_material("M_OW_Zombie_%s" % key, tex, spec["tint"])
        meshes = []
        for mname in spec["meshes"]:
            m = unreal.load_asset("%s/SkeletalMeshes/%s" % (base, mname))
            if not m:
                log("网格缺失 %s/%s" % (base, mname))
            meshes.append(m)
        if not mat or not meshes or not meshes[0]:
            log("类型 %s 资源不全，跳过" % key)
            continue
        assets[key] = {"mat": mat, "meshes": meshes}
        b = meshes[0].get_bounds()
        log("%s: 身体=%s 尺寸=(%.0f,%.0f,%.0f) 部件=%d" % (
            key, meshes[0].get_name(), b.box_extent.x * 2, b.box_extent.y * 2,
            b.box_extent.z * 2, len(meshes) - 1))

    # 1b) 玩家角色材质
    pbase = "%s/%s/%s" % (POLY, PLAYER["dir"], PLAYER["stem"])
    ptex = unreal.load_asset("%s/Textures/base_color_texture" % pbase)
    pmesh = unreal.load_asset("%s/SkeletalMeshes/%s" % (pbase, PLAYER["key"]))
    if ptex and pmesh:
        build_material("M_OW_Player_%s" % PLAYER["key"], ptex, PLAYER["tint"])
        b = pmesh.get_bounds()
        log("玩家 %s: 网格=%s 尺寸=(%.0f,%.0f,%.0f) 原点=(%.0f,%.0f,%.0f)" % (
            PLAYER["key"], pmesh.get_name(), b.box_extent.x * 2, b.box_extent.y * 2,
            b.box_extent.z * 2, b.origin.x, b.origin.y, b.origin.z))
    else:
        log("玩家模型资源缺失 %s" % pbase)

    # 2) 清掉旧部件
    removed = 0
    for a in eas.get_all_level_actors():
        if TAG_PART in [str(t) for t in a.tags]:
            eas.destroy_actor(a)
            removed += 1
    log("清理旧部件 %d" % removed)

    # 3) 换模型
    zombies = []
    for a in eas.get_all_level_actors():
        tags = [str(t) for t in a.tags]
        if TAG_ZOMBIE in tags:
            zombies.append(a)
    zombies.sort(key=lambda x: str(x.get_actor_label() or ""))
    log("关卡僵尸 %d 只" % len(zombies))

    done = 0
    for i, a in enumerate(zombies):
        key = ORDER[i % len(ORDER)]
        if key not in assets:
            key = "Chubby"
        if key not in assets:
            continue
        spec = assets[key]
        comp = a.skeletal_mesh_component
        comp.set_skeletal_mesh_asset(spec["meshes"][0])
        for s in range(max(1, comp.get_num_materials())):
            comp.set_material(s, spec["mat"])
        tags = [str(t) for t in a.tags if not str(t).startswith("owztype_")]
        tags.append("owztype_" + key)
        a.tags = tags
        loc = a.get_actor_location()
        rot = a.get_actor_rotation()
        lbl = str(a.get_actor_label() or ("OW_Zombie_%02d" % i))
        for k, m in enumerate(spec["meshes"][1:]):
            p = eas.spawn_actor_from_class(unreal.SkeletalMeshActor, loc, rot)
            p.set_actor_label("OW_ZombiePart_%s_%d" % (lbl.replace("OW_Zombie_", ""), k))
            p.tags = [TAG_PART]
            pc = p.skeletal_mesh_component
            pc.set_skeletal_mesh_asset(m)
            for s in range(max(1, pc.get_num_materials())):
                pc.set_material(s, spec["mat"])
            try:
                pc.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            except Exception:
                pass
            p.attach_to_actor(a, "", unreal.AttachmentRule.SNAP_TO_TARGET,
                              unreal.AttachmentRule.SNAP_TO_TARGET,
                              unreal.AttachmentRule.KEEP_WORLD, False)
        done += 1
    log("已换模型 %d 只" % done)

    les.save_current_level()
    log("关卡已保存")
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


try:
    main()
except Exception as e:
    import traceback
    log("ERROR " + repr(e))
    log(traceback.format_exc())
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
