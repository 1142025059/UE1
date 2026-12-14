# -*- coding: utf-8 -*-
"""导入 Quaternius《Post Apocolypse Pack》里的角色、僵尸、武器，并整理成干净的资源。

做了四件事：
  1. 每个 GLB 导入到自己的文件夹（/Game/Characters/Poly/<名字>/…）
  2. 用 GLB 自带的图集贴图建一个简单材质，挂到网格上（不依赖 Interchange 的父材质）
  3. 把又长又乱的资产名改成 PP_<名字>_<动作> 这种短名
  4. 静态网格关 Nanite、加简单碰撞

用法（编辑期）：
  UnrealEditor-Cmd.exe <uproject> -ExecutePythonScript=<本文件> -nosplash -RenderOffScreen -unattended -stdout
"""
import os
import unreal

SRC = r"D:\_workspace\ue_pro\ue_01\我的项目\Scripts\ow\assets\poly"
ROOT = "/Game/Characters/Poly"
REPORT = r"D:\_workspace\_scratch\poly_setup_report.txt"
FORCE = True

TOOLS = unreal.AssetToolsHelpers.get_asset_tools()
MEL = unreal.MaterialEditingLibrary
ESML = unreal.EditorStaticMeshLibrary

# 短名 -> GLB 文件名
MODELS = {
    "Sam": "SM_PP_UcLErL2W37_Characters_Sam",
    "Matt": "SM_PP_66kQ4dBBC7_Characters_Matt",
    "Shaun": "SM_PP_eJFT9MxzOM_Characters_Shaun",
    "Lis": "SM_PP_gjuwleUT1U_Lis",
    "ZombieChubby": "SM_PP_VlXjG0N8Eg_Zombie",
    "ZombieHalf": "SM_PP_Htcsn9OrXJ_Zombie_half",
    "BigArm": "SM_PP_KaVJET0WHx_Big_arm",
    "Zombie2": "SM_PP_22K0aSZkHV_Zombie",
    "Pistol": "SM_PP_Yp4GwKdHHO_Pistol",
    "Rifle": "SM_PP_KjHL5JJrxU_Rifle",
    "Shotgun": "SM_PP_8Z4HaN1NyS_Shotgun",
    "Smg": "SM_PP_sRkpgScNzi_Smg",
}

lines = []


def log(m):
    lines.append(str(m))
    print(m)


def build_material(name, tex):
    path = "%s/Materials/M_PP_%s" % (ROOT, name)
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        unreal.EditorAssetLibrary.delete_asset(path)
    mat = TOOLS.create_asset("M_PP_%s" % name, "%s/Materials" % ROOT,
                             unreal.Material, unreal.MaterialFactoryNew())
    if not mat:
        log("材质创建失败 " + name)
        return None
    ts = MEL.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -520, -60)
    ts.set_editor_property("texture", tex)
    MEL.connect_material_property(ts, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    r = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant, -520, 220)
    r.set_editor_property("r", 0.82)
    MEL.connect_material_property(r, "", unreal.MaterialProperty.MP_ROUGHNESS)
    s = MEL.create_material_expression(mat, unreal.MaterialExpressionConstant, -520, 300)
    s.set_editor_property("r", 0.15)
    MEL.connect_material_property(s, "", unreal.MaterialProperty.MP_SPECULAR)
    try:
        MEL.recompile_material(mat)
    except Exception as e:
        log("材质编译警告 %s: %r" % (name, e))
    unreal.EditorAssetLibrary.save_asset(path)
    return unreal.load_asset(path)


def import_model(short, fname):
    dest = "%s/%s" % (ROOT, short)
    if unreal.EditorAssetLibrary.does_directory_exist(dest):
        if not FORCE:
            return dest
        unreal.EditorAssetLibrary.delete_directory(dest)
    src = os.path.join(SRC, fname + ".glb")
    if not os.path.exists(src):
        log("缺少源文件 " + src)
        return None
    t = unreal.AssetImportTask()
    t.filename = src
    t.destination_path = dest
    t.automated = True
    t.replace_existing = True
    t.save = True
    TOOLS.import_asset_tasks([t])
    return dest


def rename(path, new_name):
    folder = "/".join(path.split("/")[:-1])
    target = "%s/%s" % (folder, new_name)
    if path == target:
        return path
    try:
        if unreal.EditorAssetLibrary.rename_asset(path, target):
            return target
    except Exception as e:
        log("改名失败 %s -> %s: %r" % (path, target, e))
    return path


def main():
    for short, fname in MODELS.items():
        dest = import_model(short, fname)
        if not dest:
            continue
        tex = None
        for p in unreal.EditorAssetLibrary.list_assets(dest, recursive=True):
            a = unreal.load_asset(p.split(".")[0])
            if a and a.get_class().get_name() == "Texture2D":
                tex = a
                break
        if not tex:
            log("%s 没有贴图" % short)
            continue
        try:
            tex.set_editor_property("never_stream", True)
            unreal.EditorAssetLibrary.save_loaded_asset(tex)
        except Exception:
            pass
        mat = build_material(short, tex)
        if not mat:
            continue

        n_sk = n_sm = n_an = 0
        for p in unreal.EditorAssetLibrary.list_assets(dest, recursive=True):
            asset = p.split(".")[0]
            a = unreal.load_asset(asset)
            if not a:
                continue
            cls = a.get_class().get_name()
            base = asset.split("/")[-1]
            if cls == "SkeletalMesh":
                try:
                    mats = a.get_editor_property("materials")
                    for m in mats:
                        m.set_editor_property("material_interface", mat)
                    a.set_editor_property("materials", mats)
                    unreal.EditorAssetLibrary.save_loaded_asset(a)
                    n_sk += 1
                except Exception as e:
                    log("挂材质失败 %s: %r" % (asset, e))
                if base.startswith("SM_PP_"):
                    rename(asset, short)
            elif cls == "StaticMesh":
                try:
                    a.set_material(0, mat)
                    try:
                        ns = a.get_editor_property("nanite_settings")
                        if ns.get_editor_property("enabled"):
                            ns.set_editor_property("enabled", False)
                            a.set_editor_property("nanite_settings", ns)
                    except Exception:
                        pass
                    try:
                        ESML.remove_collisions(a)
                        ESML.add_simple_collisions(a, unreal.ScriptingCollisionShapeType.BOX)
                    except Exception:
                        pass
                    unreal.EditorAssetLibrary.save_loaded_asset(a)
                    n_sm += 1
                except Exception as e:
                    log("静态网格处理失败 %s: %r" % (asset, e))
                if base.startswith("SM_PP_"):
                    rename(asset, short)
            elif cls == "AnimSequence":
                tail = base.split("CharacterArmature_")[-1]
                rename(asset, "PP_%s_%s" % (short, tail))
                n_an += 1
        log("%-12s 骨骼网格=%d 静态网格=%d 动画=%d" % (short, n_sk, n_sm, n_an))

    log("--- 最终资产 ---")
    for p in unreal.EditorAssetLibrary.list_assets(ROOT, recursive=True):
        a = unreal.load_asset(p.split(".")[0])
        if not a:
            continue
        cls = a.get_class().get_name()
        if cls in ("SkeletalMesh", "StaticMesh", "AnimSequence", "Texture2D"):
            log("   %s [%s]" % (p.split(".")[0], cls))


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
