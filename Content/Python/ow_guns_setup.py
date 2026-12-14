# -*- coding: utf-8 -*-
"""枪械模型升级：把方块拼的枪换成 Sculta 生成的真实几何。

流程（幂等）：
  1. 导入 Scripts/ow/assets/guns/SM_OW_Gun_*.glb（每把 2 个 mesh：金属件 + 木/聚合物件）
  2. 给 mesh 配材质、关 Nanite、去掉碰撞
  3. 删掉关卡里旧的 OW_Gun* 方块零件，按 ow_gundef 重新生成同名同标签的零件
  4. 保存关卡

用法（编辑期）：
  UnrealEditor-Cmd.exe <uproject> -ExecutePythonScript=<本文件> -nosplash -RenderOffScreen -unattended -stdout
"""
import os
import unreal

import ow_gundef

MAP = "/Game/OpenWorld/Maps/L_OW_World"
SRC_DIR = r"D:\_workspace\ue_pro\ue_01\我的项目\Scripts\ow\assets\guns"
DEST = ow_gundef.GUN_MESH_DIR
REPORT = r"D:\_workspace\_scratch\guns_setup_report.txt"
TAG_GUN = "ow_gun"
FORCE_IMPORT = True

TOOLS = unreal.AssetToolsHelpers.get_asset_tools()
ESML = unreal.EditorStaticMeshLibrary

lines = []


def log(m):
    lines.append(str(m))
    print(m)


def import_gun(stem, parts):
    base = "%s/%s/StaticMeshes" % (DEST, stem)
    paths = {k: "%s/%s" % (base, k) for k in parts}
    have = {k: unreal.load_asset(p) for k, p in paths.items()}
    if all(have.values()) and not FORCE_IMPORT:
        return have
    src = os.path.join(SRC_DIR, stem + ".glb")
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
        log("导入不完整 %s -> %s" % (stem, {k: bool(v) for k, v in have.items()}))
        return None
    return have


def setup_mesh(mesh, mat):
    try:
        mesh.set_material(0, mat)
    except Exception as e:
        log("设置材质失败: %r" % (e,))
    try:
        ns = mesh.get_editor_property("nanite_settings")
        if ns.get_editor_property("enabled"):
            ns.set_editor_property("enabled", False)
            mesh.set_editor_property("nanite_settings", ns)
    except Exception as e:
        log("关 Nanite 失败: %r" % (e,))
    try:
        ESML.remove_collisions(mesh)
    except Exception as e:
        log("去碰撞失败: %r" % (e,))
    try:
        unreal.EditorAssetLibrary.save_loaded_asset(mesh)
    except Exception as e:
        log("保存 mesh 失败: %r" % (e,))


def cleanup_imported_materials(stem):
    folder = "%s/%s/Materials" % (DEST, stem)
    try:
        for p in unreal.EditorAssetLibrary.list_assets(folder, recursive=True):
            asset = p.split(".")[0]
            if unreal.EditorAssetLibrary.does_asset_exist(asset):
                unreal.EditorAssetLibrary.delete_asset(asset)
    except Exception as e:
        log("清理导入材质失败 %s: %r" % (stem, e))


def main():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    les.load_level(MAP)
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

    mats = {}
    for key, path in ow_gundef.MATS.items():
        m = unreal.load_asset(path)
        if not m:
            log("材质缺失 %s (%s)" % (key, path))
        mats[key] = m

    # 1) 导入 + 整理网格
    for stem, parts in ow_gundef.SOURCES.items():
        have = import_gun(stem, parts)
        if not have:
            continue
        for k in parts:
            mesh = have[k]
            mat = mats.get("metal" if k == "metal" else ("wood" if k == "wood" else "dark"))
            setup_mesh(mesh, mat)
            b = mesh.get_bounds()
            log("%s/%s 尺寸=(%.1f,%.1f,%.1f) 原点偏移=(%.1f,%.1f,%.1f) 三角=%s" % (
                stem, k, b.box_extent.x * 2, b.box_extent.y * 2, b.box_extent.z * 2,
                b.origin.x, b.origin.y, b.origin.z, mesh.get_num_triangles(0)))
        cleanup_imported_materials(stem)

    # 2) 换掉关卡里的旧零件
    removed = 0
    for a in eas.get_all_level_actors():
        lbl = str(a.get_actor_label() or "")
        if lbl.startswith("OW_Gun"):
            eas.destroy_actor(a)
            removed += 1
    log("删除旧枪零件 %d" % removed)

    start = None
    for a in eas.get_all_level_actors():
        if str(a.get_actor_label() or "") == "OW_PlayerStart":
            start = a.get_actor_location()
            break
    if start is None:
        start = unreal.Vector(6200.0, -2600.0, 260.0)

    made = 0
    for gidx in sorted(ow_gundef.GUNS.keys()):
        spec = ow_gundef.GUNS[gidx]
        for pidx, (pname, path, matkey, off) in enumerate(spec["parts"]):
            mesh = unreal.load_asset(path)
            if not mesh:
                log("零件网格缺失 %s" % path)
                continue
            a = eas.spawn_actor_from_class(
                unreal.StaticMeshActor,
                unreal.Vector(start.x, start.y, start.z + 3200.0 + gidx * 200.0 + pidx * 60.0),
                unreal.Rotator(0.0, 0.0, 0.0))
            a.set_actor_label(ow_gundef.part_label(gidx, pidx))
            a.tags = [TAG_GUN, ow_gundef.part_tag(gidx)]
            comp = a.static_mesh_component
            comp.set_static_mesh(mesh)
            comp.set_mobility(unreal.ComponentMobility.MOVABLE)
            try:
                comp.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
            except Exception as e:
                log("关碰撞失败: %r" % (e,))
            if mats.get(matkey):
                comp.set_material(0, mats[matkey])
            a.set_actor_scale3d(unreal.Vector(1.0, 1.0, 1.0))
            a.set_actor_hidden_in_game(True)
            made += 1
    log("生成新枪零件 %d" % made)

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
