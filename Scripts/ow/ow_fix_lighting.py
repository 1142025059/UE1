"""
ow_fix_lighting.py — 修正关卡光照（黑屏根因修复）

背景：ow_bootstrap_world.py 建太阳时用了 unreal.Rotator(-45, 30, 0)，
但 UE Python 的 Rotator 构造顺序是 (roll, pitch, yaw)，结果太阳 pitch=+35（朝上照），
地面与建筑全部无直射光 -> 进游戏全黑。

本脚本做四件事：
1. 太阳 rotation 用关键字方式重设为 pitch=-42 / yaw=35（真正朝下照）
2. 太阳强度 6 lux，可移动，投射阴影
3. 天光 intensity=1，实时捕获，下半球不强制黑
4. 后处理体积 unbound + 直方图自动曝光（min 0.03 / max 8）

运行：
  UnrealEditor-Cmd.exe <uproject> -ExecutePythonScript="<this file>" ^
    -unattended -nosplash -nopause -DDC-ForceMemoryCache -stdout
注意：运行前必须关闭占用该 uasset/umap 的编辑器或游戏进程，否则保存会静默失败。
"""
import unreal

MAP = "/Game/OpenWorld/Maps/L_OW_World"

les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
les.load_level(MAP)
eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

changed = []

for a in eas.get_all_level_actors():
    cls = a.get_class().get_name()

    if cls == "DirectionalLight":
        rot = unreal.Rotator()
        rot.pitch = -42.0
        rot.yaw = 35.0
        rot.roll = 0.0
        a.set_actor_rotation(rot, False)
        c = a.get_component_by_class(unreal.DirectionalLightComponent)
        c.set_editor_property("intensity", 6.0)
        c.set_editor_property("cast_shadows", True)
        c.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
        r = a.get_actor_rotation()
        changed.append("sun pitch=%.1f yaw=%.1f" % (r.pitch, r.yaw))

    elif cls == "SkyLight":
        c = a.get_component_by_class(unreal.SkyLightComponent)
        c.set_editor_property("intensity", 1.0)
        c.set_editor_property("real_time_capture", True)
        c.set_editor_property("lower_hemisphere_is_black", False)
        c.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
        c.set_editor_property("source_type", unreal.SkyLightSourceType.SLS_CAPTURED_SCENE)
        try:
            c.recapture_sky()
        except Exception:
            pass
        changed.append("skylight intensity=1 realtime=True")

    elif cls == "PostProcessVolume":
        try:
            a.set_editor_property("unbound", True)
            s = a.get_editor_property("settings")
            s.set_editor_property("auto_exposure_method", unreal.AutoExposureMethod.AEM_HISTOGRAM)
            s.set_editor_property("auto_exposure_min_brightness", 0.03)
            s.set_editor_property("auto_exposure_max_brightness", 8.0)
            a.set_editor_property("settings", s)
            changed.append("ppv unbound + histogram exposure")
        except Exception as e:
            changed.append("ppv error: " + repr(e))

ok = unreal.EditorLoadingAndSavingUtils.save_map(
    unreal.EditorLevelLibrary.get_editor_world(), MAP)

print("ow_fix_lighting:")
for s in changed:
    print("  - " + s)
print("  saved=%s" % ok)
