# -*- coding: utf-8 -*-
"""无窗口自测：在编辑器里自动进入 PIE 跑一段，然后退出。
只在命令行带 -owtest 时启用，正常游玩不受影响。
用真实时钟推进，避免 tick 的 dt 为 0 卡住。
"""
import unreal
import time

MAP = "/Game/OpenWorld/Maps/L_OW_World"
LOG = r"D:\_workspace\_scratch\ow_test.log"

try:
    MATH = unreal.MathLibrary
except Exception:
    MATH = unreal.KismetMathLibrary

_state = {"t0": None, "phase": "init", "handle": None, "hb": 0.0, "n": 0,
          "cap_t": 0.0, "shots": 0, "cap": None, "rt": None}
_fp = None


def log(msg):
    global _fp
    if _fp is None:
        _fp = open(LOG, "a", encoding="utf-8")
    _fp.write("%s [test] %s\n" % (time.strftime("%H:%M:%S"), msg))
    _fp.flush()


def prepare_capture():
    """在编辑期放一个带 tag 的 SceneCapture2D，PIE 会把它复制进游戏世界。"""
    s = _state
    try:
        eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
        for a in eas.get_all_level_actors():
            if "ow_cap" in list(a.tags):
                eas.destroy_actor(a)
        world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
        loc = unreal.Vector(6200.0 + 520.0, -2600.0 + 620.0, 400.0)
        rot = MATH.find_look_at_rotation(loc, unreal.Vector(6200.0, -2600.0, 180.0))
        cap = eas.spawn_actor_from_class(unreal.SceneCapture2D, loc, rot)
        cap.set_actor_label("OW_Capture")
        cap.tags = ["ow_cap"]
        rt = unreal.RenderingLibrary.create_render_target2d(
            world, 960, 540, unreal.TextureRenderTargetFormat.RTF_RGBA8, unreal.LinearColor(0, 0, 0, 0), True)
        comp = cap.capture_component2d
        comp.texture_target = rt
        comp.capture_source = unreal.SceneCaptureSource.SCS_FINAL_COLOR_LDR
        comp.fov_angle = 95.0
        s["rt"] = rt
        log("抓帧相机已就位")
    except Exception as e:
        log("抓帧相机准备失败: %r" % (e,))


def do_capture():
    s = _state
    try:
        eu = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
        gw = eu.get_game_world()
        if not gw:
            return
        caps = list(unreal.GameplayStatics.get_all_actors_with_tag(gw, "ow_cap"))
        if not caps:
            return
        comp = caps[0].capture_component2d
        rt = comp.texture_target
        if not rt:
            return
        comp.capture_scene()
        s["shots"] += 1
        name = "pie_%02d.png" % s["shots"]
        try:
            unreal.RenderingLibrary.export_render_target(gw, rt, r"D:\_workspace\_scratch", name)
        except Exception:
            rt.export_to_disk(r"D:\_workspace\_scratch\\" + name)
        log("抓帧 " + name)
    except Exception as e:
        log("抓帧失败: %r" % (e,))


def begin_play():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    for name in ("editor_request_begin_play", "editor_play_simulate"):
        fn = getattr(les, name, None)
        if fn:
            try:
                fn()
                log("已请求 PIE: " + name)
                return True
            except Exception as e:
                log("%s 失败: %r" % (name, e))
    return False


def end_play():
    les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    for name in ("editor_request_end_play", "editor_stop_play"):
        fn = getattr(les, name, None)
        if fn:
            try:
                fn()
                log("已请求结束 PIE: " + name)
                return
            except Exception as e:
                log("%s 失败: %r" % (name, e))


def tick(dt):
    s = _state
    s["n"] += 1
    now = time.time()
    if s["t0"] is None:
        s["t0"] = now
    el = now - s["t0"]

    if now - s["hb"] > 2.0:
        s["hb"] = now
        log("心跳 phase=%s 已过 %.1fs tick=%d" % (s["phase"], el, s["n"]))

    if s["phase"] == "init":
        try:
            les = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
            les.load_level(MAP)
            log("地图已加载")
        except Exception as e:
            log("加载地图失败: %r" % (e,))
        s["phase"] = "wait"
        s["t0"] = now
    elif s["phase"] == "wait":
        if el > 2.0:
            prepare_capture()
            if begin_play():
                s["phase"] = "play"
                s["t0"] = now
            else:
                s["phase"] = "done"
                s["t0"] = now
    elif s["phase"] == "play":
        s["cap_t"] += dt
        if s["cap_t"] > 3.0:
            s["cap_t"] = 0.0
            do_capture()
        if el > 25.0:
            log("自测结束")
            end_play()
            s["phase"] = "done"
            s["t0"] = now
    elif s["phase"] == "done":
        if el > 3.0:
            try:
                unreal.SystemLibrary.quit_game()
            except Exception:
                pass
    return True


def start():
    cmd = ""
    try:
        cmd = unreal.SystemLibrary.get_command_line() or ""
    except Exception:
        pass
    if "owtest" not in cmd:
        return
    log("自测启动")
    _state["handle"] = unreal.register_ticker_callback(tick)


start()
