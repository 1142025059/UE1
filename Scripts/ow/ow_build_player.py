"""
ow_build_player.py — 构建可玩的第三人称玩家

背景（踩过的坑，别再犯）：
- UE 5.9 的 TP_ThirdPersonBP 模板资产里，SCS 确实带 CameraBoom(SpringArm) + FollowCamera，
  但在 -ExecutePythonScript 的 unattended 会话里读 CDO 会读不到（缓存/生成时机问题），
  所以「读 CDO 判断有没有相机」是不可靠的 —— 要读实例。
- 新建一个空 Character 蓝图（BP_OW_Player）往 SCS 里加组件是可行的（SubobjectDataSubsystem），
  但新建蓝图没有输入事件图，所以它只能看不能走。
- 正确组合：让 BP_OW_Player 继承 BP_ThirdPersonCharacter（继承 IA_Move/IA_Look 等输入），
  同时保留自己 SCS 里的 SpringArm + Camera，再在关卡里放一个实例并设 AutoPossess=Player0。

本脚本：
1. 创建/复用 BP_OW_Player（父类 Character）
2. 在 SCS 里补 SpringArm(420) + Camera(90°)
3. reparent 到 BP_ThirdPersonCharacter_C，继承输入
4. 关卡里放置实例并设 AutoPossess Player0
5. 保存蓝图与关卡

运行前必须关闭占用 uasset/umap 的进程。
"""
import unreal

PAWN = "/Game/OpenWorld/Blueprints/BP_OW_Player"
PARENT = "/Game/ThirdPerson/Blueprints/BP_ThirdPersonCharacter"
MAP = "/Game/OpenWorld/Maps/L_OW_World"

sub = unreal.get_engine_subsystem(unreal.SubobjectDataSubsystem)


def obj_of(handle):
    data = sub.k2_find_subobject_data_from_handle(handle)
    return unreal.SubobjectDataBlueprintFunctionLibrary.get_object(data)


def ensure_blueprint():
    if unreal.EditorAssetLibrary.does_asset_exist(PAWN):
        bp = unreal.load_asset(PAWN)
    else:
        factory = unreal.BlueprintFactory()
        factory.set_editor_property("parent_class", unreal.Character)
        tools = unreal.AssetToolsHelpers.get_asset_tools()
        bp = tools.create_asset("BP_OW_Player", "/Game/OpenWorld/Blueprints",
                                unreal.Blueprint, factory)
    bp.modify()
    return bp


def ensure_camera(bp):
    handles = sub.k2_gather_subobject_data_for_blueprint(bp)
    root = handles[0]
    arm_handle = None
    has_cam = False
    for h in handles:
        o = obj_of(h)
        if not o:
            continue
        cn = o.get_class().get_name()
        if cn == "SpringArmComponent" and arm_handle is None:
            arm_handle = h
            arm_obj = o
        if cn == "CameraComponent":
            has_cam = True

    if arm_handle is None:
        p = unreal.AddNewSubobjectParams()
        p.set_editor_property("parent_handle", root)
        p.set_editor_property("new_class", unreal.SpringArmComponent)
        p.set_editor_property("blueprint_context", bp)
        arm_handle = sub.add_new_subobject(p)[0]
        arm_obj = obj_of(arm_handle)

    # 注意：都是「目标臂」，第三人称必须开 use_pawn_control_rotation
    arm_obj.set_editor_property("target_arm_length", 420.0)
    arm_obj.set_editor_property("use_pawn_control_rotation", True)
    arm_obj.set_editor_property("probe_size", 10.0)
    arm_obj.set_editor_property("do_collision_test", True)
    r = unreal.Rotator()
    r.pitch = -12.0
    r.yaw = 0.0
    r.roll = 0.0
    arm_obj.set_editor_property("relative_rotation", r)

    if not has_cam:
        p2 = unreal.AddNewSubobjectParams()
        p2.set_editor_property("parent_handle", arm_handle)
        p2.set_editor_property("new_class", unreal.CameraComponent)
        p2.set_editor_property("blueprint_context", bp)
        cam_handle = sub.add_new_subobject(p2)[0]
        cam_obj = obj_of(cam_handle)
        cam_obj.set_editor_property("field_of_view", 90.0)


def main():
    bp = ensure_blueprint()
    ensure_camera(bp)

    parent = unreal.load_asset(PARENT)
    if bp.get_editor_property("parent_class") != parent.generated_class():
        unreal.BlueprintEditorLibrary.reparent_blueprint(bp, parent.generated_class())

    unreal.BlueprintEditorLibrary.compile_blueprint(bp)
    unreal.EditorAssetLibrary.save_asset(PAWN, False)

    # 关卡实例
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    les.load_level(MAP)
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)

    for a in eas.get_all_level_actors():
        if a.get_class().get_name() == "BP_OW_Player_C":
            a.destroy_actor()

    pawn = eas.spawn_actor_from_class(bp.generated_class(),
                                     unreal.Vector(0.0, 0.0, 250.0),
                                     unreal.Rotator(roll=0.0, pitch=0.0, yaw=0.0))
    pawn.set_actor_label("OW_PlayerSpawn")
    pawn.set_editor_property("auto_possess_player", unreal.AutoReceiveInput.PLAYER0)

    arms = pawn.get_components_by_class(unreal.SpringArmComponent)
    cams = pawn.get_components_by_class(unreal.CameraComponent)
    print("ow_build_player: arms=%s cams=%s" % ([x.get_name() for x in arms],
                                                [x.get_name() for x in cams]))

    ok = unreal.EditorLoadingAndSavingUtils.save_map(
        unreal.EditorLevelLibrary.get_editor_world(), MAP)
    print("  saved=%s" % ok)


main()
