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


def make_cam(tag, loc, rot, res=(1280, 720)):
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    cap = eas.spawn_actor_from_class(unreal.SceneCapture2D, loc, rot)
    cap.set_actor_label(tag)
    cap.tags = [tag]
    rt = unreal.RenderingLibrary.create_render_target2d(
        world, res[0], res[1], unreal.TextureRenderTargetFormat.RTF_RGBA8,
        unreal.LinearColor(0, 0, 0, 0), True)
    comp = cap.capture_component2d
    comp.texture_target = rt
    comp.capture_source = unreal.SceneCaptureSource.SCS_FINAL_COLOR_LDR
    comp.fov_angle = 95.0
    return cap


def prepare_capture():
    """编辑期放两个抓帧相机：观察位 + 玩家第一视角。"""
    s = _state
    try:
        eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
        for a in eas.get_all_level_actors():
            if "ow_cap" in list(a.tags) or "ow_pov" in list(a.tags):
                eas.destroy_actor(a)
        # 观察位：站在出生点斜后上方，能同时看到角色与街区
        loc = unreal.Vector(6200.0 - 420.0, -2600.0 - 300.0, 470.0)
        rot = MATH.find_look_at_rotation(loc, unreal.Vector(6200.0, -2600.0, 195.0))
        make_cam("ow_cap", loc, rot)
        make_cam("ow_pov", loc, rot)
        log("抓帧相机已就位（观察 + 第一视角）")
    except Exception as e:
        log("抓帧相机准备失败: %r" % (e,))


def do_capture():
    """直接抓 PIE 视口截图（带 HUD），最能反映玩家真正看到的画面。"""
    s = _state
    s["shots"] += 1
    name = "pov_%02d.png" % s["shots"]
    ok = False
    try:
        unreal.AutomationLibrary.take_high_res_screenshot(
            1600, 900, name, r"D:\_workspace\_scratch")
        ok = True
    except Exception as e:
        log("高分辨率截图失败: %r" % (e,))
    if not ok:
        try:
            eu = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
            gw = eu.get_game_world()
            for tag, prefix in (("ow_cap", "pie"), ("ow_pov", "pov")):
                caps = list(unreal.GameplayStatics.get_all_actors_with_tag(gw, tag))
                if not caps:
                    continue
                comp = caps[0].capture_component2d
                comp.capture_scene()
                rt = comp.texture_target
                if rt:
                    unreal.RenderingLibrary.export_render_target(
                        gw, rt, r"D:\_workspace\_scratch", "%s_%02d.png" % (prefix, s["shots"]))
        except Exception as e:
            log("抓帧失败: %r" % (e,))
    log("抓帧 %02d" % s["shots"])


def diagnose_once():
    """进 PIE 后做一次诊断：射线返回结构 + 数字键能否读到。"""
    try:
        eu = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
        gw = eu.get_game_world()
        if not gw:
            return
        pc = unreal.GameplayStatics.get_player_controller(gw, 0)
        pawn = unreal.GameplayStatics.get_player_pawn(gw, 0)
        if not pawn:
            return
        loc = pawn.get_actor_location()
        hit = unreal.SystemLibrary.line_trace_single(
            gw, loc + unreal.Vector(0, 0, 400), loc - unreal.Vector(0, 0, 1600),
            unreal.TraceTypeQuery.TRACE_TYPE_QUERY1, False, [pawn],
            unreal.DrawDebugTrace.NONE, True)
        log("DIAG hit=%r" % (hit,))
        if hit:
            try:
                d = hit.to_dict()
                log("DIAG dict keys: " + ", ".join(sorted(d.keys())))
                for k in ("location", "impact_point", "actor", "bone_name", "distance"):
                    log("DIAG dict[%s]=%r" % (k, d.get(k)))
            except Exception as e:
                log("DIAG to_dict 失败: %r" % (e,))
            for name in ("location", "impact_point", "actor", "hit_actor", "bone_name"):
                try:
                    log("DIAG attr %s = %r" % (name, getattr(hit, name)))
                except Exception as e:
                    log("DIAG attr %s 不可用: %r" % (name, e))
        for kn in ("One", "Two", "Three", "R", "LeftMouseButton"):
            try:
                k = unreal.Key()
                k.set_editor_property("key_name", kn)
                log("DIAG key %s -> is_down=%s" % (kn, pc.is_input_key_down(k) if pc else "no pc"))
            except Exception as e:
                log("DIAG key %s 构造/读取失败: %r" % (kn, e))
    except Exception as e:
        log("DIAG 异常: %r" % (e,))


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


def game_call(name, *a):
    try:
        import ow_game
        f = getattr(ow_game._game, name, None)
        if f is None:
            log("调用 %s 不存在" % name)
            return
        f(*a)
        log("调用 %s(%s) 成功" % (name, ",".join(str(x) for x in a)))
    except Exception as e:
        log("调用 %s 失败: %r" % (name, e))


def report_state():
    try:
        import ow_game
        g = ow_game._game
        log("STATE 枪=%s 弹药=%s 备用=%s hp=%.0f 击杀=%d 射击=%d 命中=%d 存活=%d 区域=%s" % (
            g.weapons.cfg["name"], g.weapons.ammo, g.weapons.reserve, g.hp,
            g.kills, g.shots, g.hits, sum(1 for z in g.zombies if z["alive"]), g.zone_name))
    except Exception as e:
        log("STATE 读取失败: %r" % (e,))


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
        if not s.get("diag"):
            s["diag"] = True
            diagnose_once()
            try:
                import ow_game
                log("键盘直读=%s" % ow_game._game.kb.ok)
            except Exception as e:
                log("键盘检查失败: %r" % (e,))
        for t, idx in ((6.0, 1), (12.0, 2), (18.0, 0)):
            key = "sw_%d" % idx
            if el > t and not s.get(key):
                s[key] = True
                game_call("switch_to", idx)
                report_state()
        s["cap_t"] += dt
        if s["cap_t"] > 3.0:
            s["cap_t"] = 0.0
            do_capture()
        if el > 30.0:
            log("自测结束")
            report_state()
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
