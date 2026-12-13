# -*- coding: utf-8 -*-
import unreal

lines = []
try:
    lines.append("get_world doc: " + str(unreal.SystemLibrary.get_world.__doc__)[:300])
except Exception as e:
    lines.append("get_world doc 失败: %r" % (e,))
for call in ["unreal.SystemLibrary.get_world()",
             "unreal.SystemLibrary.get_world(None)"]:
    try:
        lines.append("%s -> %r" % (call, eval(call)))
    except Exception as e:
        lines.append("%s 失败: %r" % (call, e))
for cls_name in ["GameInstanceSubsystem", "EngineSubsystem", "WorldSubsystem"]:
    cls = getattr(unreal, cls_name, None)
    if cls is None:
        continue
    try:
        lines.append("get_engine_subsystem(%s) -> %r" % (cls_name, unreal.get_engine_subsystem(cls)))
    except Exception as e:
        lines.append("get_engine_subsystem(%s) 失败: %r" % (cls_name, e))
open(r"D:\_workspace\_scratch\gmode_probe2.txt", "w", encoding="utf-8").write("\n".join(lines))
