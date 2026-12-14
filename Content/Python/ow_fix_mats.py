# -*- coding: utf-8 -*-
"""给角色材质补上"用于骨骼网格"的用法标记。

新建材质默认没有 bUsedWithSkeletalMesh，运行时挂到骨骼网格上会被引擎回退成
WorldGridMaterial（灰白棋盘格）。这里统一补上并保存。

用法（编辑期）：
  UnrealEditor-Cmd.exe <uproject> -ExecutePythonScript=<本文件> -nosplash -RenderOffScreen -unattended -stdout
"""
import unreal

PKG = "/Game/OpenWorld/Materials"
REPORT = r"D:\_workspace\_scratch\fix_mats_report.txt"
MEL = unreal.MaterialEditingLibrary

lines = []


def log(m):
    lines.append(str(m))
    print(m)


def main():
    fixed = 0
    total = 0
    for p in unreal.EditorAssetLibrary.list_assets(PKG, recursive=True):
        path = p.split(".")[0]
        a = unreal.load_asset(path)
        if not a or a.get_class().get_name() != "Material":
            continue
        total += 1
        before = False
        try:
            before = bool(a.get_editor_property("used_with_skeletal_mesh"))
        except Exception:
            pass
        if before:
            continue
        ok = False
        try:
            ok = bool(MEL.set_material_usage(a, unreal.MaterialUsage.MATUSAGE_SKELETAL_MESH))
        except Exception as e:
            log("set_material_usage 失败 %s: %r" % (path, e))
        if not ok:
            try:
                a.set_editor_property("used_with_skeletal_mesh", True)
                ok = True
            except Exception as e:
                log("set_editor_property 失败 %s: %r" % (path, e))
        if ok:
            try:
                unreal.EditorAssetLibrary.save_loaded_asset(a)
            except Exception as e:
                log("保存失败 %s: %r" % (path, e))
            fixed += 1
            log("已补用法标记: %s" % path)
    log("材质 %d 个，补标记 %d 个" % (total, fixed))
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
