# -*- coding: utf-8 -*-
"""OW 关卡布置脚本（编辑期运行一次）
在 L_OW_World 里摆好：敌人、曳光弹池、枪口闪光、玩家手里的枪。
运行时不再生成任何 Actor，只按 tag 找到它们并驱动。
"""
import unreal
import random
import math

MAP = "/Game/OpenWorld/Maps/L_OW_World"
SKM = "/Game/Characters/Mannequins/Meshes/SKM_Manny_Simple.SKM_Manny_Simple"
ANIM_IDLE = "/Game/Characters/Mannequins/Anims/Unarmed/MM_Idle.MM_Idle"
ANIM_RUN = "/Game/Characters/Mannequins/Anims/Unarmed/Jog/MF_Unarmed_Jog_Fwd.MF_Unarmed_Jog_Fwd"
CUBE = "/Engine/BasicShapes/Cube.Cube"
SPHERE = "/Engine/BasicShapes/Sphere.Sphere"

TAG_ZOMBIE = "ow_zombie"
TAG_TRACER = "ow_tracer"
TAG_MUZZLE = "ow_muzzle"
TAG_GUN = "ow_gun"

report = []


def log(msg):
    report.append(str(msg))


def load_assets():
    d = {}
    for key, path in (("skm", SKM), ("idle", ANIM_IDLE), ("run", ANIM_RUN),
                      ("cube", CUBE), ("sphere", SPHERE)):
        a = unreal.load_asset(path)
        log("load %s -> %s" % (path, a.get_name() if a else "None"))
        d[key] = a
    return d


def clear_old(eas):
    removed = 0
    for a in eas.get_all_level_actors():
        tags = list(a.tags)
        if any(t in tags for t in (TAG_ZOMBIE, TAG_TRACER, TAG_MUZZLE, TAG_GUN)):
            eas.destroy_actor(a)
            removed += 1
    log("清理旧物件: %d" % removed)


def ground_z(world, x, y):
    hit = unreal.SystemLibrary.line_trace_single(
        world, unreal.Vector(x, y, 6000.0), unreal.Vector(x, y, -6000.0),
        unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [], unreal.DrawDebugTrace.NONE, True)
    if hit:
        return hit.to_tuple()[4].z
    return 50.0


def make_zombie(eas, assets, loc, rot, idx):
    a = eas.spawn_actor_from_class(unreal.SkeletalMeshActor, loc, rot)
    a.set_actor_label("OW_Zombie_%02d" % idx)
    a.tags = [TAG_ZOMBIE]
    comp = a.skeletal_mesh_component
    comp.set_skeletal_mesh_asset(assets["skm"])
    comp.set_animation_mode(unreal.AnimationMode.ANIMATION_SINGLE_NODE)
    comp.play_animation(assets["run"], True)
    comp.set_collision_enabled(unreal.CollisionEnabled.QUERY_AND_PHYSICS)
    return a


def make_static(eas, mesh, loc, rot, scale, label, tag, hidden):
    a = eas.spawn_actor_from_class(unreal.StaticMeshActor, loc, rot)
    a.set_actor_label(label)
    a.tags = [tag]
    a.static_mesh_component.set_static_mesh(mesh)
    a.set_actor_scale3d(scale)
    a.set_actor_hidden_in_game(hidden)
    a.set_mobility(unreal.ComponentMobility.MOVABLE)
    return a


def main():
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    les.load_level(MAP)
    assets = load_assets()
    clear_old(eas)

    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()

    # 找出生点：优先 OW_PlayerStart，并清理旧的 OW_Boot_Start，避免出生位置随机
    starts = [a for a in eas.get_all_level_actors() if a.get_class().get_name() == "PlayerStart"]
    keep = None
    for a in starts:
        if a.get_actor_label() == "OW_PlayerStart":
            keep = a
    if keep is None and starts:
        keep = starts[0]
    for a in starts:
        if a is not keep:
            log("删除多余出生点: %s" % a.get_actor_label())
            eas.destroy_actor(a)
    if keep:
        sp = keep.get_actor_location()
    else:
        sp = unreal.Vector(6200.0, -2600.0, 260.0)
    log("出生点: %.0f %.0f %.0f" % (sp.x, sp.y, sp.z))
    log("出生点地面高度: %.0f" % ground_z(world, sp.x, sp.y))

    rng = random.Random(20261214)
    idx = 0
    rings = [(2600.0, 8), (4300.0, 9), (6800.0, 9)]
    for radius, count in rings:
        for i in range(count):
            ang = rng.uniform(0, math.pi * 2)
            x = sp.x + math.cos(ang) * radius * rng.uniform(0.75, 1.15)
            y = sp.y + math.sin(ang) * radius * rng.uniform(0.75, 1.15)
            z = ground_z(world, x, y) + 100.0
            rot = unreal.Rotator(0.0, 0.0, rng.uniform(0, 360))
            make_zombie(eas, assets, unreal.Vector(x, y, z), rot, idx)
            idx += 1
    log("敌人: %d" % idx)

    # 曳光弹池
    for i in range(10):
        make_static(eas, assets["cube"], unreal.Vector(sp.x, sp.y, sp.z + 3000),
                    unreal.Rotator(0, 0, 0), unreal.Vector(0.05, 0.05, 1.0),
                    "OW_Tracer_%02d" % i, TAG_TRACER, True)
    log("曳光弹池: 10")

    # 枪口闪光
    for i in range(2):
        make_static(eas, assets["sphere"], unreal.Vector(sp.x, sp.y, sp.z + 3100),
                    unreal.Rotator(0, 0, 0), unreal.Vector(0.12, 0.12, 0.12),
                    "OW_Muzzle_%02d" % i, TAG_MUZZLE, True)
    log("枪口闪光: 2")

    # 玩家手里的枪
    make_static(eas, assets["cube"], unreal.Vector(sp.x, sp.y, sp.z + 3200),
                unreal.Rotator(0, 0, 0), unreal.Vector(0.055, 0.055, 0.34),
                "OW_Gun", TAG_GUN, False)
    log("枪械模型: 1")

    les.save_current_level()
    log("关卡已保存")


try:
    main()
except Exception as e:
    import traceback
    log("ERROR " + repr(e))
    log(traceback.format_exc())
finally:
    open(r"D:\_workspace\_scratch\setup_report.txt", "w", encoding="utf-8").write("\n".join(report))
