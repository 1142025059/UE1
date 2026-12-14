# -*- coding: utf-8 -*-
"""材质与观感：重建角色/建筑/地面材质（更暗、更饱和、带脏污），并关掉导入网格的 Nanite。

为什么单独一个脚本：材质是资产，改颜色要删了重建；重建后引用会断，
所以这里顺手把建筑 mesh 的材质重新挂回去，地面也直接换材质。

用法（编辑期）：
  UnrealEditor-Cmd.exe <uproject> -ExecutePythonScript=<本文件> -nosplash -RenderOffScreen -unattended -stdout
"""
import json
import os
import unreal

MAP = "/Game/OpenWorld/Maps/L_OW_World"
PKG = "/Game/OpenWorld/Materials"
BLDG_INDEX = r"D:\_workspace\ue_pro\ue_01\我的项目\Scripts\ow\assets\bldg\bldg_index.json"
REPORT = r"D:\_workspace\_scratch\mats_setup_report.txt"

TOOLS = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary

# 角色/道具用纯色材质：(名称, 颜色, 粗糙度, 高光)
FLAT = [
    ("M_OW_T_Asphalt", (0.045, 0.047, 0.052), 0.94, 0.10),
    ("M_OW_T_Player", (0.050, 0.070, 0.042), 0.78, 0.22),
    ("M_OW_T_ZombieA", (0.085, 0.125, 0.055), 0.88, 0.12),
    ("M_OW_T_ZombieB", (0.150, 0.050, 0.040), 0.86, 0.14),
    ("M_OW_T_ZombieC", (0.055, 0.065, 0.085), 0.90, 0.10),
    ("M_OW_T_Concrete", (0.200, 0.195, 0.185), 0.92, 0.08),
    ("M_OW_T_GunMetal", (0.090, 0.095, 0.105), 0.36, 0.55),
    ("M_OW_T_GunDark", (0.030, 0.032, 0.036), 0.46, 0.40),
    ("M_OW_T_GunWood", (0.170, 0.085, 0.035), 0.60, 0.25),
    ("M_OW_T_Flash", (1.000, 0.820, 0.350), 0.40, 0.00),
]

WALL_COLORS = {
    "A": ("M_OW_Bldg_Brick", (0.190, 0.082, 0.058)),
    "B": ("M_OW_Bldg_Concrete", (0.175, 0.175, 0.168)),
    "C": ("M_OW_Bldg_Metal", (0.060, 0.100, 0.110)),
    "D": ("M_OW_Bldg_Plaster", (0.245, 0.200, 0.140)),
}
TRIM = ("M_OW_Bldg_Trim", (0.270, 0.265, 0.250), 0.72, 0.0, 0.25)
GLASS = ("M_OW_Bldg_Glass", (0.010, 0.016, 0.028), 0.08, 0.65, 0.9)

lines = []


def log(m):
    lines.append(str(m))
    print(m)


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


def fresh(name):
    """删掉旧资产并新建一个同名材质。"""
    path = "%s/%s" % (PKG, name)
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        try:
            unreal.EditorAssetLibrary.delete_asset(path)
        except Exception as e:
            log("删除旧材质失败 %s: %r" % (name, e))
    mat = TOOLS.create_asset(name, PKG, unreal.Material, unreal.MaterialFactoryNew())
    if not mat:
        log("材质创建失败 " + name)
    return mat, path


def save(mat, path):
    try:
        MEL.recompile_material(mat)
    except Exception as e:
        log("材质编译警告 %s: %r" % (path, e))
    unreal.EditorAssetLibrary.save_asset(path)


def build_flat(name, rgb, rough, spec, metal=0.0):
    mat, path = fresh(name)
    if not mat:
        return None
    col = E(mat, unreal.MaterialExpressionVectorParameter, -520, -60)
    col.set_editor_property("parameter_name", "Color")
    col.set_editor_property("default_value", unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0))
    MEL.connect_material_property(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(const(mat, -520, 120, rough), "", unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.connect_material_property(const(mat, -520, 200, metal), "", unreal.MaterialProperty.MP_METALLIC)
    MEL.connect_material_property(const(mat, -520, 280, spec), "", unreal.MaterialProperty.MP_SPECULAR)
    save(mat, path)
    return unreal.load_asset(path)


def build_wall(name, rgb):
    mat, path = fresh(name)
    if not mat:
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
    L(const(mat, -1100, -360, 0.58), "", lh, "A")
    L(const(mat, -1100, -160, 1.0), "", lh, "B")
    L(sat, "", lh, "Alpha")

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
    L(const(mat, -650, 420, 0.72), "", ls, "A")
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
    save(mat, path)
    return unreal.load_asset(path)


def build_ground(name):
    """沥青：大块色斑 + 细颗粒 + 油渍。"""
    mat, path = fresh(name)
    if not mat:
        return None
    wp = E(mat, unreal.MaterialExpressionWorldPosition, -1900, 0)

    def wave(axis, period, y):
        m = mask(mat, -1650, y, r=(axis == "x"), g=(axis == "y"))
        L(wp, "", m, "")
        d = E(mat, unreal.MaterialExpressionDivide, -1450, y)
        L(m, "", d, "A")
        L(const(mat, -1450, y + 70, period), "", d, "B")
        s = E(mat, unreal.MaterialExpressionSine, -1300, y)
        L(d, "", s, "")
        a = E(mat, unreal.MaterialExpressionAbs, -1150, y)
        L(s, "", a, "")
        return a

    # 大块色斑
    p1 = wave("x", 900.0, -200)
    p2 = wave("y", 700.0, 0)
    pm = E(mat, unreal.MaterialExpressionMultiply, -980, -100)
    L(p1, "", pm, "A")
    L(p2, "", pm, "B")
    patch = E(mat, unreal.MaterialExpressionLinearInterpolate, -800, -100)
    L(const(mat, -980, -220, 0.040), "", patch, "A")
    L(const(mat, -980, -20, 0.072), "", patch, "B")
    L(pm, "", patch, "Alpha")

    # 细颗粒
    g1 = wave("x", 23.0, 220)
    g2 = wave("y", 19.0, 420)
    gm = E(mat, unreal.MaterialExpressionMultiply, -980, 320)
    L(g1, "", gm, "A")
    L(g2, "", gm, "B")
    grain = E(mat, unreal.MaterialExpressionLinearInterpolate, -800, 320)
    L(const(mat, -980, 220, 0.86), "", grain, "A")
    L(const(mat, -980, 420, 1.12), "", grain, "B")
    L(gm, "", grain, "Alpha")

    # 油渍：稀疏暗斑
    o1 = wave("x", 410.0, 640)
    o2 = wave("y", 370.0, 840)
    om = E(mat, unreal.MaterialExpressionMultiply, -980, 740)
    L(o1, "", om, "A")
    L(o2, "", om, "B")
    op = E(mat, unreal.MaterialExpressionPower, -800, 740)
    L(om, "", op, "Base")
    L(const(mat, -980, 900, 5.0), "", op, "Exp")
    oil = E(mat, unreal.MaterialExpressionLinearInterpolate, -620, 740)
    L(const(mat, -800, 860, 0.55), "", oil, "A")
    L(const(mat, -800, 940, 1.0), "", oil, "B")
    L(op, "", oil, "Alpha")

    c1 = E(mat, unreal.MaterialExpressionMultiply, -600, 0)
    L(patch, "", c1, "A")
    L(grain, "", c1, "B")
    c2 = E(mat, unreal.MaterialExpressionMultiply, -420, 100)
    L(c1, "", c2, "A")
    L(oil, "", c2, "B")
    col = E(mat, unreal.MaterialExpressionConstant3Vector, -420, -120)
    col.set_editor_property("constant", unreal.LinearColor(1.0, 0.98, 0.95, 1.0))
    c3 = E(mat, unreal.MaterialExpressionMultiply, -240, 0)
    L(c2, "", c3, "A")
    L(col, "", c3, "B")
    MEL.connect_material_property(c3, "", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(const(mat, -240, 240, 0.93), "", unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.connect_material_property(const(mat, -240, 320, 0.12), "", unreal.MaterialProperty.MP_SPECULAR)
    save(mat, path)
    return unreal.load_asset(path)


def disable_nanite(mesh):
    try:
        ns = mesh.get_editor_property("nanite_settings")
        if ns.get_editor_property("enabled"):
            ns.set_editor_property("enabled", False)
            mesh.set_editor_property("nanite_settings", ns)
            return True
    except Exception as e:
        log("Nanite 设置失败 %s: %r" % (mesh.get_name(), e))
    return False


def main():
    for name, rgb, rough, spec in FLAT:
        if build_flat(name, rgb, rough, spec):
            log("材质 OK " + name)

    walls = {}
    for key, (mname, rgb) in WALL_COLORS.items():
        walls[key] = build_wall(mname, rgb)
        if walls[key]:
            log("材质 OK " + mname)
    m_trim = build_flat(TRIM[0], TRIM[1], TRIM[2], TRIM[4], TRIM[3])
    m_glass = build_flat(GLASS[0], GLASS[1], GLASS[2], GLASS[4], GLASS[3])
    m_ground = build_ground("M_OW_Ground")
    log("地面材质 %s" % ("OK" if m_ground else "失败"))

    # 建筑 mesh：重新挂材质 + 关 Nanite
    with open(BLDG_INDEX, "r", encoding="utf-8") as f:
        index = {b["name"]: b for b in json.load(f)}
    re_mat = 0
    nano = 0
    for p in unreal.EditorAssetLibrary.list_assets("/Game/OpenWorld/Meshes/Bldg", recursive=True):
        a = unreal.load_asset(p.split(".")[0])
        if not a or a.get_class().get_name() != "StaticMesh":
            continue
        folder = p.split("/")[5] if len(p.split("/")) > 5 else ""
        b = index.get(folder)
        part = p.split("/")[-1].split(".")[0]
        if b:
            mat = {"body": walls.get(b["style"]) or m_trim, "trim": m_trim,
                   "glass": m_glass}.get(part)
            if mat:
                try:
                    a.set_material(0, mat)
                    re_mat += 1
                except Exception as e:
                    log("挂材质失败 %s: %r" % (p, e))
        if disable_nanite(a):
            nano += 1
        try:
            unreal.EditorAssetLibrary.save_loaded_asset(a)
        except Exception as e:
            log("保存失败 %s: %r" % (p, e))

    for p in unreal.EditorAssetLibrary.list_assets("/Game/OpenWorld/Meshes/Props", recursive=True):
        a = unreal.load_asset(p.split(".")[0])
        if not a or a.get_class().get_name() != "StaticMesh":
            continue
        if disable_nanite(a):
            nano += 1
        try:
            unreal.EditorAssetLibrary.save_loaded_asset(a)
        except Exception as e:
            log("保存失败 %s: %r" % (p, e))
    log("建筑 mesh 重新挂材质 %d 个，关闭 Nanite %d 个" % (re_mat, nano))

    # 地面：把旧地面材质全部换成 M_OW_Ground
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    les.load_level(MAP)
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    n = 0
    for a in eas.get_all_level_actors():
        if not isinstance(a, unreal.StaticMeshActor):
            continue
        try:
            comp = a.static_mesh_component
            cur = comp.get_material(0)
            key = cur.get_path_name().split(".")[-1] if cur else ""
            if ("Ground" in key or "Asphalt" in key or key == "WorldGridMaterial"):
                comp.set_material(0, m_ground)
                n += 1
        except Exception:
            continue
    log("地面换材质 %d 个" % n)
    log("关卡保存=%s" % unreal.EditorLoadingAndSavingUtils.save_current_level())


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
