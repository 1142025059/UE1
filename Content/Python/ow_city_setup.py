# -*- coding: utf-8 -*-
"""城市升级：把方块楼换成 Sculta 生成的真实几何建筑（窗洞/窗框/玻璃/女儿墙/屋顶设备）。

流程（幂等）：
  1. 建材质：4 种墙面（带高度脏污 + 斑驳）+ 线脚 + 玻璃
  2. 导入 Scripts/ow/assets/bldg/SM_OW_Bldg_*.glb（每栋 3 个 mesh：body/trim/glass）
  3. 给 mesh 配材质、加简单盒体碰撞，删掉导入时顺带生成的材质
  4. 删掉关卡里的旧方块楼，按原位置/朝向生成新楼
  5. 保存关卡

用法（编辑期）：
  UnrealEditor-Cmd.exe <uproject> -ExecutePythonScript=<本文件> -nosplash -RenderOffScreen -unattended -stdout
"""
import json
import os
import unreal

MAP = "/Game/OpenWorld/Maps/L_OW_World"
SRC_DIR = r"D:\_workspace\ue_pro\ue_01\我的项目\Scripts\ow\assets\bldg"
DEST = "/Game/OpenWorld/Meshes/Bldg"
PKG = "/Game/OpenWorld/Materials"
REPORT = r"D:\_workspace\_scratch\city_setup_report.txt"
FORCE_IMPORT = False

TOOLS = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary
ESML = unreal.EditorStaticMeshLibrary

WALL_COLORS = {
    "A": ("M_OW_Bldg_Brick", (0.300, 0.165, 0.125)),
    "B": ("M_OW_Bldg_Concrete", (0.330, 0.330, 0.320)),
    "C": ("M_OW_Bldg_Metal", (0.150, 0.205, 0.215)),
    "D": ("M_OW_Bldg_Plaster", (0.400, 0.350, 0.270)),
}

lines = []


def log(m):
    lines.append(str(m))
    print(m)


# ---------------- 材质 ----------------

def E(mat, cls, x, y):
    return MEL.create_material_expression(mat, cls, x, y)


def L(a, ao, b, bi):
    return MEL.connect_material_expressions(a, ao, b, bi)


def mask(mat, x, y, r=False, g=False, b=False):
    m = E(mat, unreal.MaterialExpressionComponentMask, x, y)
    m.set_editor_property("r", r)
    m.set_editor_property("g", g)
    m.set_editor_property("b", b)
    m.set_editor_property("a", False)
    return m


def const(mat, x, y, v):
    c = E(mat, unreal.MaterialExpressionConstant, x, y)
    c.set_editor_property("r", float(v))
    return c


def build_wall(name, rgb):
    path = "%s/%s" % (PKG, name)
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        return unreal.load_asset(path)
    mat = TOOLS.create_asset(name, PKG, unreal.Material, unreal.MaterialFactoryNew())
    if not mat:
        log("材质创建失败 " + name)
        return None
    wp = E(mat, unreal.MaterialExpressionWorldPosition, -1700, 0)

    # 高度脏污：越靠近地面越暗
    mz = mask(mat, -1450, -260, b=True)
    L(wp, "", mz, "")
    dz = E(mat, unreal.MaterialExpressionDivide, -1250, -260)
    L(mz, "", dz, "A")
    L(const(mat, -1250, -180, 420.0), "", dz, "B")
    sat = E(mat, unreal.MaterialExpressionSaturate, -1100, -260)
    L(dz, "", sat, "")
    lh = E(mat, unreal.MaterialExpressionLinearInterpolate, -950, -260)
    L(const(mat, -1100, -360, 0.62), "", lh, "A")
    L(const(mat, -1100, -160, 1.0), "", lh, "B")
    L(sat, "", lh, "Alpha")

    # 斑驳：三个方向的正弦相乘
    def wave(axis, period, y):
        m = mask(mat, -1450, y, r=(axis == "x"), g=(axis == "y"), b=(axis == "z"))
        L(wp, "", m, "")
        d = E(mat, unreal.MaterialExpressionDivide, -1250, y)
        L(m, "", d, "A")
        L(const(mat, -1250, y + 70, period), "", d, "B")
        s = E(mat, unreal.MaterialExpressionSine, -1100, y)
        L(d, "", s, "")
        a = E(mat, unreal.MaterialExpressionAbs, -950, y)
        L(s, "", a, "")
        return a

    ax = wave("x", 260.0, 120)
    ay = wave("y", 260.0, 320)
    az = wave("z", 130.0, 520)
    m1 = E(mat, unreal.MaterialExpressionMultiply, -800, 200)
    L(ax, "", m1, "A")
    L(ay, "", m1, "B")
    m2 = E(mat, unreal.MaterialExpressionMultiply, -650, 300)
    L(m1, "", m2, "A")
    L(az, "", m2, "B")
    ls = E(mat, unreal.MaterialExpressionLinearInterpolate, -500, 300)
    L(const(mat, -650, 420, 0.80), "", ls, "A")
    L(const(mat, -650, 500, 1.0), "", ls, "B")
    L(m2, "", ls, "Alpha")

    col = E(mat, unreal.MaterialExpressionVectorParameter, -800, -40)
    col.set_editor_property("parameter_name", "Color")
    col.set_editor_property("default_value", unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0))
    mu = E(mat, unreal.MaterialExpressionMultiply, -500, 0)
    L(col, "", mu, "A")
    L(lh, "", mu, "B")
    mu2 = E(mat, unreal.MaterialExpressionMultiply, -300, 100)
    L(mu, "", mu2, "A")
    L(ls, "", mu2, "B")
    MEL.connect_material_property(mu2, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(const(mat, -300, 300, 0.90), "", unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.connect_material_property(const(mat, -300, 380, 0.06), "", unreal.MaterialProperty.MP_SPECULAR)
    try:
        MEL.recompile_material(mat)
    except Exception as e:
        log("材质编译警告 %s: %r" % (name, e))
    unreal.EditorAssetLibrary.save_asset(path)
    log("材质 OK " + name)
    return unreal.load_asset(path)


def build_flat(name, rgb, rough, metal, spec):
    path = "%s/%s" % (PKG, name)
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        return unreal.load_asset(path)
    mat = TOOLS.create_asset(name, PKG, unreal.Material, unreal.MaterialFactoryNew())
    if not mat:
        return None
    col = E(mat, unreal.MaterialExpressionVectorParameter, -520, -60)
    col.set_editor_property("parameter_name", "Color")
    col.set_editor_property("default_value", unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0))
    MEL.connect_material_property(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(const(mat, -520, 120, rough), "", unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.connect_material_property(const(mat, -520, 200, metal), "", unreal.MaterialProperty.MP_METALLIC)
    MEL.connect_material_property(const(mat, -520, 280, spec), "", unreal.MaterialProperty.MP_SPECULAR)
    try:
        MEL.recompile_material(mat)
    except Exception as e:
        log("材质编译警告 %s: %r" % (name, e))
    unreal.EditorAssetLibrary.save_asset(path)
    log("材质 OK " + name)
    return unreal.load_asset(path)


# ---------------- 主流程 ----------------

def import_building(name):
    """导入一栋楼，返回 (body, trim, glass) 三个 StaticMesh。"""
    base = "%s/%s/StaticMeshes" % (DEST, name)
    paths = {"body": "%s/body" % base, "trim": "%s/trim" % base, "glass": "%s/glass" % base}
    have = {k: unreal.load_asset(p) for k, p in paths.items()}
    if all(have.values()) and not FORCE_IMPORT:
        return have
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
    have = {k: unreal.load_asset(p) for k, p in paths.items()}
    if not all(have.values()):
        log("导入不完整 %s -> %s" % (name, {k: bool(v) for k, v in have.items()}))
        return None
    return have


def setup_mesh(mesh, mat, with_collision):
    try:
        mesh.set_material(0, mat)
    except Exception as e:
        log("设置材质失败: %r" % (e,))
    if with_collision:
        try:
            ESML.remove_collisions(mesh)
            ESML.add_simple_collisions(mesh, unreal.ScriptingCollisionShapeType.BOX)
        except Exception as e:
            log("加碰撞失败: %r" % (e,))
    try:
        unreal.EditorAssetLibrary.save_loaded_asset(mesh)
    except Exception as e:
        log("保存 mesh 失败: %r" % (e,))


def cleanup_imported_materials(name):
    folder = "%s/%s/Materials" % (DEST, name)
    try:
        for p in unreal.EditorAssetLibrary.list_assets(folder, recursive=True):
            asset = p.split(".")[0]
            if unreal.EditorAssetLibrary.does_asset_exist(asset):
                unreal.EditorAssetLibrary.delete_asset(asset)
    except Exception as e:
        log("清理导入材质失败 %s: %r" % (name, e))


def main():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    les.load_level(MAP)
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

    mats = {}
    for key, (mname, rgb) in WALL_COLORS.items():
        mats[key] = build_wall(mname, rgb)
    m_trim = build_flat("M_OW_Bldg_Trim", (0.470, 0.465, 0.440), 0.72, 0.0, 0.25)
    m_glass = build_flat("M_OW_Bldg_Glass", (0.012, 0.018, 0.030), 0.08, 0.65, 0.9)

    with open(os.path.join(SRC_DIR, "bldg_index.json"), "r", encoding="utf-8") as f:
        index = json.load(f)
    log("待替换建筑 %d 栋" % len(index))

    # 旧楼先清掉
    removed = 0
    for a in list(eas.get_all_level_actors()):
        lb = a.get_actor_label()
        if lb.startswith("OW_Boot_Bldg_") or lb.startswith("OW_New_") or lb.startswith("OW_City_"):
            eas.destroy_actor(a)
            removed += 1
    log("清理旧楼物件 %d 个" % removed)

    spawned = 0
    for i, b in enumerate(index):
        meshes = import_building(b["name"])
        if not meshes:
            continue
        setup_mesh(meshes["body"], mats[b["style"]] or m_trim, True)
        setup_mesh(meshes["trim"], m_trim, False)
        setup_mesh(meshes["glass"], m_glass, False)
        cleanup_imported_materials(b["name"])

        for part in ("body", "trim", "glass"):
            a = eas.spawn_actor_from_class(
                unreal.StaticMeshActor,
                unreal.Vector(b["x"], b["y"], 0.0),
                unreal.Rotator(0.0, 0.0, b["yaw"]))
            if a is None:
                log("spawn 失败 %s/%s" % (b["name"], part))
                continue
            smc = a.static_mesh_component
            smc.set_static_mesh(meshes[part])
            if part != "body":
                try:
                    smc.set_collision_profile_name("NoCollision")
                except Exception:
                    pass
            a.set_actor_label("OW_City_%03d_%s" % (b["idx"], part))
            try:
                a.set_editor_property("tags", ["OW.City.Bldg"])
            except Exception:
                pass
            spawned += 1
        if i % 10 == 0:
            log("... %d/%d" % (i + 1, len(index)))

    ok = unreal.EditorLoadingAndSavingUtils.save_current_level()
    log("生成物件 %d 个，关卡保存=%s" % (spawned, ok))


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
