# -*- coding: utf-8 -*-
"""关卡杂项清理：删掉用不上的寻路网格体积（敌人是脚本驱动的，不需要 NavMesh），
避免 PIE 里一直弹"需要重写寻路网格体"的红字。幂等，可重复跑。

用法（编辑期）：
  UnrealEditor-Cmd.exe <uproject> -ExecutePythonScript=<本文件> -nosplash -RenderOffScreen -unattended -stdout
"""
import unreal

MAP = "/Game/OpenWorld/Maps/L_OW_World"
REPORT = r"D:\_workspace\_scratch\level_fix_report.txt"

lines = []


def log(m):
    lines.append(str(m))
    print(m)


def main():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    les.load_level(MAP)
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

    kill = []
    for a in eas.get_all_level_actors():
        cls = a.get_class().get_name()
        if "NavMeshBounds" in cls or "NavBounds" in cls or "NavigationBounds" in cls:
            kill.append((cls, str(a.get_actor_label() or "")))
    log("寻路体积 %d 个：%s" % (len(kill), kill))
    for a in eas.get_all_level_actors():
        cls = a.get_class().get_name()
        if "NavMeshBounds" in cls or "NavBounds" in cls or "NavigationBounds" in cls:
            eas.destroy_actor(a)
    log("已删除 %d 个" % len(kill))

    # 定向光只留一个：运行时补光是脚本生成的，编辑器里不该有两个互相抢
    suns = [a for a in eas.get_all_level_actors()
            if a.get_class().get_name() == "DirectionalLight"]
    log("定向光 %d 个：%s" % (len(suns), [str(s.get_actor_label() or "") for s in suns]))
    # 补光的"前向着色优先级"调高一点，主光才是唯一的前向/半透明光源，编辑器不再报抢光源
    for a in suns:
        if "Fill" not in str(a.get_actor_label() or ""):
            continue
        try:
            c = a.get_component_by_class(unreal.DirectionalLightComponent)
            c.set_editor_property("forward_shading_priority", 1)
            log("补光前向优先级 -> 1")
        except Exception as e:
            log("设置补光优先级失败: %r" % (e,))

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
