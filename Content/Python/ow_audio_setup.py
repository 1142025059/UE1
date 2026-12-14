# -*- coding: utf-8 -*-
"""把 Content/OpenWorld/Audio 下的 wav 导入成 SoundWave 资产（幂等，可重复跑）。

用法（编辑期）：
  UnrealEditor-Cmd.exe <uproject> -ExecutePythonScript=<绝对路径> -nosplash -RenderOffscreen -unattended -stdout
"""
import os
import unreal

SRC_DIR = r"D:\_workspace\ue_pro\ue_01\我的项目\Content\OpenWorld\Audio"
DEST = "/Game/OpenWorld/Audio"
LOOP_NAMES = ("S_OW_Wind",)
REPORT = r"D:\_workspace\_scratch\audio_import_report.txt"

lines = []


def log(msg):
    lines.append(str(msg))
    print(msg)


def main():
    if not os.path.isdir(SRC_DIR):
        log("源目录不存在: %s" % SRC_DIR)
        return
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    tasks = []
    names = []
    for fn in sorted(os.listdir(SRC_DIR)):
        if not fn.lower().endswith(".wav"):
            continue
        name = os.path.splitext(fn)[0]
        t = unreal.AssetImportTask()
        t.filename = os.path.join(SRC_DIR, fn)
        t.destination_path = DEST
        t.destination_name = name
        t.automated = True
        t.replace_existing = True
        t.replace_existing_settings = True
        t.save = True
        tasks.append(t)
        names.append(name)
    if not tasks:
        log("没有可导入的 wav")
        return
    tools.import_asset_tasks(tasks)
    ok = 0
    for name in names:
        path = "%s/%s" % (DEST, name)
        a = unreal.load_asset(path)
        if not a:
            log("导入失败: %s" % name)
            continue
        ok += 1
        if any(name.startswith(p) for p in LOOP_NAMES):
            try:
                a.set_editor_property("looping", True)
                unreal.EditorAssetLibrary.save_loaded_asset(a)
                log("循环已开: %s" % name)
            except Exception as e:
                log("设置循环失败 %s: %r" % (name, e))
        try:
            log("OK %-24s %.2fs" % (name, a.get_editor_property("duration")))
        except Exception:
            log("OK %s" % name)
    log("导入完成 %d/%d" % (ok, len(names)))


try:
    main()
except Exception as e:
    log("导入脚本异常: %r" % (e,))

try:
    with open(REPORT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
except Exception:
    pass
