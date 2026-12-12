# -*- coding: utf-8 -*-
"""
OW 世界落地 —— 在 UE 编辑器内运行，把 OW_WorldLayout.csv 变成关卡里的真实 Actor。

做的事：
  1. 确保 /OpenWorld/Maps 目录存在
  2. 打开（不存在则新建）主关卡 L_OW_World
  3. 按 OW_WorldLayout.csv 每行 spawn 一个 TargetPoint：
       ZONE_*   -> 区域中心，Tag = OW.District.<Id>
       其余     -> 地标锚点，Tag = OW.Landmark.<RowId>[.Shelter]
  4. 每个区域额外放一个 BoxTrigger 作为流式加载/威胁判定的边界
  5. 保存关卡

不做的：不建蓝图、不改节点图、不碰 /ZombieSurvival、不删任何东西。
重复跑是安全的：已存在的同 Tag Actor 会跳过（按 Actor Label 判定）。

用法（编辑器 Output Log，模式切 Python）：
    exec(open(r"D:/_workspace/ue_pro/ue_01/我的项目/Scripts/ow/ow_worldgen.py").read())

命令行（必须先释放编辑器锁）：
    "D:/_workspace/UE/UE_5.9/Engine/Binaries/Win64/UnrealEditor-Cmd.exe" ^
      "D:/_workspace/ue_pro/ue_01/我的项目/我的项目.uproject" ^
      -run=pythonscript -script="D:/_workspace/ue_pro/ue_01/我的项目/Scripts/ow/ow_worldgen.py" ^
      -unattended -nosplash -nullrhi

归属：@A（世界层）
"""

import csv
import unreal

MAP_PATH = "/Game/OpenWorld/Maps/L_OW_World"
MAP_DIR = "/Game/OpenWorld/Maps"
LAYOUT_CSV = r"D:/_workspace/ue_pro/ue_01/我的项目/Docs/DataTables/OW_WorldLayout.csv"
ZONE_HALF_M = 300.0


# ---------------------------------------------------------------- 工具

def log(msg):
    print("[OW-WORLDGEN] " + str(msg))
    unreal.log("[OW-WORLDGEN] " + str(msg))


def warn(msg):
    print("[OW-WORLDGEN][WARN] " + str(msg))
    unreal.log_warning("[OW-WORLDGEN] " + str(msg))


def read_layout(path):
    with open(path, "r", encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.reader(fh))
    header = rows[0]
    body = [r for r in rows[1:] if r and any(c.strip() for c in r)]
    return [dict(zip(header, r)) for r in body]


def ensure_level():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    if unreal.EditorAssetLibrary.does_asset_exist(MAP_PATH):
        log("关卡已存在，直接打开 " + MAP_PATH)
        les.load_level(MAP_PATH)
        return False

    if not unreal.EditorAssetLibrary.does_directory_exist(MAP_DIR):
        unreal.EditorAssetLibrary.make_directory(MAP_DIR)

    ok = les.new_level(MAP_PATH)
    log("新建关卡 %s -> %s" % (MAP_PATH, ok))
    return True


def existing_labels():
    labels = set()
    sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for a in sub.get_all_level_actors():
        try:
            labels.add(a.get_actor_label())
        except Exception:
            pass
    return labels


def spawn(cls, label, x, y, z, yaw, tags):
    sub = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    loc = unreal.Vector(x, y, z)
    rot = unreal.Rotator(0.0, yaw, 0.0)
    actor = sub.spawn_actor_from_class(cls, loc, rot)
    if actor is None:
        warn("spawn 失败 " + label)
        return None
    actor.set_actor_label(label)
    try:
        actor.set_editor_property("tags", tags)
    except Exception:
        pass
    return actor


# ---------------------------------------------------------------- 主流程

def main():
    log("======== Ashfall OW 世界落地开始 ========")

    if unreal.EditorAssetLibrary.does_directory_exist("/Game/ZombieSurvival"):
        log("检测到 /ZombieSurvival，本脚本不会触碰它")

    rows = read_layout(LAYOUT_CSV)
    log("布局表 %d 行" % len(rows))

    created_level = ensure_level()
    have = existing_labels()

    anchor_cls = unreal.TargetPoint
    zones = landmarks = skipped = 0

    for r in rows:
        rid = r["RowId"].strip()
        did = r["DistrictId"].strip()
        x = float(r["WorldX"]); y = float(r["WorldY"]); z = float(r["WorldZ"])
        yaw = float(r["RotationYaw"]) if r["RotationYaw"].strip() else 0.0
        tag = r["ActorTag"].strip()

        label = "OW_" + rid
        if label in have:
            skipped += 1
            continue

        if r["Kind"] == "DistrictCenter":
            spawn(anchor_cls, label, x, y, z, 0.0, [tag])
            # 区域边界盒：600x600 m -> 半宽 300 m，高度 200 m
            box = spawn(unreal.TriggerBox, label + "_Zone", x, y, z, 0.0,
                        ["OW.Zone." + did])
            if box is not None:
                try:
                    comps = box.get_components_by_class(unreal.BoxComponent)
                    if comps:
                        comps[0].set_box_extent(
                            unreal.Vector(ZONE_HALF_M * 100.0,
                                          ZONE_HALF_M * 100.0, 20000.0), True)
                except Exception as exc:
                    warn("TriggerBox 尺寸设置失败 %s: %s" % (did, exc))
            zones += 1
        else:
            spawn(anchor_cls, label, x, y, z, yaw, [tag])
            landmarks += 1

    save_ok = unreal.EditorLoadingAndSavingUtils.save_current_level()

    log("======== 完成：区 %d / 地标 %d / 跳过已存在 %d / 保存 %s ========"
        % (zones, landmarks, skipped, save_ok))
    if created_level:
        log("提示：这是新关卡，记得在 World Settings 里设 GameMode，"
            "并按 Docs/04 第 11 节拼块面")


main()
