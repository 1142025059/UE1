# -*- coding: utf-8 -*-
"""
OW 编辑器脚手架 —— 在 UE 编辑器内的 Python 环境中运行。

做什么：
  1. 建 Content/OpenWorld/ 目录树
  2. 建两个空蓝图骨架（BP_OW_WorldDirector / BP_OW_SpawnAnchor），父类 AActor
  3. 建三张子关卡的空壳（L_OW_Region_R04 / C02 / I03）—— 可选，失败不致命
  4. 打印"只能手动做"的清单（结构体 / 枚举 / DataTable 导入）

不做什么：
  - 不改任何已有资产、不删东西、不碰 ZombieSurvival/ 目录
  - 不生成蓝图节点图（Python 改 K2 图极度不可靠，宁可手拖）

怎么跑：
  编辑器中 Window > Developer Tools > Output Log，输入框切到 "Python"，粘贴执行：

      exec(open(r"D:/_workspace/ue_pro/ue_01/我的项目/Scripts/ow/ow_scaffold_editor.py").read())

  或者命令行（需先释放编辑器锁）：

      "D:/_workspace/UE/UE_5.9/Engine/Binaries/Win64/UnrealEditor-Cmd.exe" \
        "D:/_workspace/ue_pro/ue_01/我的项目/我的项目.uproject" \
        -run=pythonscript -script="D:/_workspace/ue_pro/ue_01/我的项目/Scripts/ow/ow_scaffold_editor.py" \
        -unattended -nosplash -nullrhi

归尾：@A（世界层）
状态：**已弃用** —— 被 `ow_worldgen.py` 取代（那个脚本已在工程副本上实测跑通，
      产出 L_OW_World.umap + 43 个锚点）。本脚本只保留"建目录 / 建空蓝图"用途。

⚠️ 2026-12-13 修正：原脚本用 `/OpenWorld` 作为包路径，UE 会报
   "Can't convert the path ... because it does not map to a root"。
   UE 的资产包路径必须挂 `/Game`（= Content 目录）。已改为 `/Game/OpenWorld`。
"""

import unreal

# ----------------------------------------------------------------------------
# 配置
# ----------------------------------------------------------------------------

ROOT = "/Game/OpenWorld"

FOLDERS = [
    f"{ROOT}/Data",
    f"{ROOT}/Blueprints",
    f"{ROOT}/Maps",
    f"{ROOT}/Anchor",
    f"{ROOT}/Weather",
    f"{ROOT}/Art/Meshes",
    f"{ROOT}/Art/Materials",
    f"{ROOT}/Audio",
]

# (资产名, 父类名, 目标目录)
BLUEPRINTS = [
    ("BP_OW_WorldDirector", "Actor", f"{ROOT}/Blueprints"),
    ("BP_OW_SpawnAnchor", "Actor", f"{ROOT}/Anchor"),
]

LEVELS = [
    f"{ROOT}/Maps/L_OW_Region_R04",
    f"{ROOT}/Maps/L_OW_Region_C02",
    f"{ROOT}/Maps/L_OW_Region_B00",
    f"{ROOT}/Maps/L_OW_Region_I03",
    f"{ROOT}/Maps/L_OW_Region_H01",
    f"{ROOT}/Maps/L_OW_Region_W05",
    f"{ROOT}/Maps/L_OW_Region_F07",
    f"{ROOT}/Maps/L_OW_Region_M09",
    f"{ROOT}/Maps/L_OW_World_Persistent",
]

_log: list[str] = []


def log(msg: str) -> None:
    _log.append(msg)
    unreal.log(f"[OW] {msg}")


def warn(msg: str) -> None:
    _log.append("  WARN " + msg)
    unreal.log_warning(f"[OW] {msg}")


def err(msg: str) -> None:
    _log.append("  ERR  " + msg)
    unreal.log_error(f"[OW] {msg}")


# ----------------------------------------------------------------------------
# 1. 目录
# ----------------------------------------------------------------------------

def ensure_folders() -> int:
    made = 0
    for folder in FOLDERS:
        if unreal.EditorAssetLibrary.does_directory_exist(folder):
            continue
        if unreal.EditorAssetLibrary.make_directory(folder):
            made += 1
            log(f"目录已建 {folder}")
        else:
            err(f"目录创建失败 {folder}")
    if made == 0:
        log("目录树已存在，跳过")
    return made


# ----------------------------------------------------------------------------
# 2. 蓝图骨架
# ----------------------------------------------------------------------------

def ensure_blueprints() -> int:
    made = 0
    tools = unreal.AssetToolsHelpers.get_asset_tools()

    for asset_name, parent_name, package_path in BLUEPRINTS:
        full = f"{package_path}/{asset_name}"
        if unreal.EditorAssetLibrary.does_asset_exist(full):
            log(f"已存在，跳过 {full}")
            continue

        parent = getattr(unreal, parent_name, None)
        if parent is None:
            err(f"找不到父类 {parent_name}")
            continue

        factory = unreal.BlueprintFactory()
        factory.set_editor_property("parent_class", parent)

        try:
            bp = tools.create_asset(asset_name, package_path, unreal.Blueprint, factory)
        except Exception as exc:  # noqa: BLE001
            err(f"创建蓝图失败 {asset_name}: {exc}")
            continue

        if bp is None:
            err(f"创建蓝图返回空 {asset_name}")
            continue

        # 只改"能被脚本安全改"的元数据，不碰节点图
        try:
            bp.set_editor_property("blueprint_description",
                                   "Ashfall / OpenWorld — owner: @A")
        except Exception:
            pass

        made += 1
        log(f"蓝图已建 {full}")
    return made


# ----------------------------------------------------------------------------
# 3. 子关卡空壳
# ----------------------------------------------------------------------------

def ensure_levels() -> int:
    level_sub = None
    for attr in ("LevelEditorSubsystem", "LevelEditorSubsystem"):
        level_sub = getattr(unreal, attr, None)
        if level_sub is not None:
            break

    if level_sub is None:
        warn("本引擎无 LevelEditorSubsystem，子关卡请在编辑器里手动 File > New Level 建")
        return 0

    try:
        subsystem = unreal.get_editor_subsystem(level_sub)
    except Exception as exc:  # noqa: BLE001
        warn(f"取 LevelEditorSubsystem 失败（{exc}），跳过关卡创建")
        return 0

    made = 0
    for path in LEVELS:
        if unreal.EditorAssetLibrary.does_asset_exist(path):
            log(f"关卡已存在，跳过 {path}")
            continue
        try:
            # 注意：new_level 会切换当前打开的关卡，务必最后执行
            subsystem.new_level(path)
            made += 1
            log(f"关卡已建 {path}")
        except Exception as exc:  # noqa: BLE001
            err(f"创建关卡失败 {path}: {exc}")
    return made


# ----------------------------------------------------------------------------
# 4. 手动清单
# ----------------------------------------------------------------------------

MANUAL_CHECKLIST = """
只能手动做的 4 件事（UE 没有稳定的 Python 接口）：

  [1] 建 5 个 User-Defined Struct（Content/OpenWorld/Data/ 右键 > Blueprint > Structure）
      FOWDistrictRow   —— 照 Docs/DataTables/OW_Districts.csv  第二行
      FOWLandmarkRow   —— 照 OW_Landmarks.csv  第二行（注意有 bCanShelter 列）
      FOWWeatherRow    —— 照 OW_Weather.csv    第二行
      FOWTideRow       —— 照 OW_Tides.csv      第二行
      FOWEventRow      —— 照 OW_Events.csv     第二行
      (*) 字段名大小写要一模一样，否则导入会静默丢列

  [2] 建 3 个 Enum（Content/OpenWorld/Data/ 右键 > Blueprint > Enumeration）
      EOW_Phase        : Dawn, Day, Dusk, Night
      EOW_Weather      : Clear, Overcast, Rain, Storm, Fog, Ashfall
      EOW_AnchorRole   : Door, Window, Alley, Street, Rooftop, Interior
      (*) 名字和 INTERFACES.md 第 3.1 节对齐，@B 要按这套接

  [3] 导入 DataTable（右键 CSV > Import > 选对应 Row Struct）
      Docs/DataTables/OW_Districts.csv   -> DT_OW_Districts
      Docs/DataTables/OW_Landmarks.csv   -> DT_OW_Landmarks
      Docs/DataTables/OW_Weather.csv     -> DT_OW_Weather
      Docs/DataTables/OW_Tides.csv       -> DT_OW_Tides
      Docs/DataTables/OW_Events.csv      -> DT_OW_Events
      (*) 导入前先跑 Scripts/ow/ow_validate_tables.py

  [4] BP_OW_WorldDirector 里手拖（Python 改节点图不可靠）
      - 变量：GameDay / ClockHour / Phase / SecondsToNightfall /
              CurrentDistrict / bPlayerSheltered / NightThreatMultiplier
      - Event Dispatcher：OnPhaseChanged / OnDistrictChanged /
              OnWeatherChanged / OnNightResolved
      - 函数：GetSpawnAnchors / GetThreatMultiplier / IsNight / GetShelterScore
      详见 Collab/INTERFACES.md 第 1.1 节

  [关于任务系统] D-005 已裁决：不做任务链 / 日志 / 追踪 / 委托。
      任何"目标追踪"类 UI 都不许加。处境事件只给二选一，不记进度。
"""


# ----------------------------------------------------------------------------
# main
# ----------------------------------------------------------------------------

def main() -> None:
    log("======== Ashfall OW 脚手架 开始 ========")

    if unreal.EditorAssetLibrary.does_directory_exist("/ZombieSurvival"):
        log("检测到 /ZombieSurvival（@B 的目录），本次操作不会触碰它")
    else:
        warn("没检测到 /ZombieSurvival，确认工程是不是还没被 @B 初始化")

    folders = ensure_folders()
    bps = ensure_blueprints()
    levels = ensure_levels()   # 放最后：会切换当前关卡

    log(f"======== 完成：目录 {folders} / 蓝图 {bps} / 关卡 {levels} ========")
    log("手动清单见 Output Log 下方")
    unreal.log(MANUAL_CHECKLIST)


main()
