# -*- coding: utf-8 -*-
"""无窗口自测：在编辑器里自动进入 PIE 跑一段，然后退出。
只在命令行带 -owtest 时启用，正常游玩不受影响。

v0.3 起自测不再直接调 fire()，而是用 SendInput 注入**真实的鼠标/键盘事件**，
走和玩家完全一样的输入链路（Win32 GetAsyncKeyState），这样"能不能开火"才算真验过。
"""
import unreal
import time
import math

MAP = "/Game/OpenWorld/Maps/L_OW_World"
LOG = r"D:\_workspace\_scratch\ow_test.log"
OUT = r"D:\_workspace\_scratch"

try:
    MATH = unreal.MathLibrary
except Exception:
    MATH = unreal.KismetMathLibrary

_state = {"t0": None, "phase": "init", "handle": None, "hb": 0.0, "n": 0,
          "cap_t": 0.0, "shots": 0, "gunshots": 0, "steps": {}, "ups": []}
_fp = None


def log(msg):
    global _fp
    if _fp is None:
        _fp = open(LOG, "a", encoding="utf-8")
    _fp.write("%s [test] %s\n" % (time.strftime("%H:%M:%S"), msg))
    _fp.flush()


# ---------------- 真实输入注入 ----------------
def _input_structs():
    import ctypes
    from ctypes import wintypes

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                    ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("dwExtraInfo", ctypes.c_void_p)]

    class MOUSEINPUT(ctypes.Structure):
        _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG),
                    ("mouseData", wintypes.DWORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_void_p)]

    class _U(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _U)]

    return ctypes, INPUT


def inject_key(vk, down):
    try:
        ctypes, INPUT = _input_structs()
        inp = INPUT()
        inp.type = 1  # INPUT_KEYBOARD
        inp.ki.wVk = vk
        inp.ki.dwFlags = 0 if down else 0x0002
        n = ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        log("注入键 vk=0x%02X %s -> %d" % (vk, "按下" if down else "抬起", n))
    except Exception as e:
        log("注入键失败: %r" % (e,))


def inject_mouse(left, down):
    try:
        ctypes, INPUT = _input_structs()
        inp = INPUT()
        inp.type = 0  # INPUT_MOUSE
        inp.mi.dwFlags = (0x0002 if left else 0x0008) if down else (0x0004 if left else 0x0010)
        n = ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        log("注入鼠标 %s %s -> %d" % ("左键" if left else "右键",
                                 "按下" if down else "抬起", n))
    except Exception as e:
        log("注入鼠标失败: %r" % (e,))


def tap(vk, hold_ticks=3):
    """像真人一样点一下：按下后隔几帧再抬起。"""
    inject_key(vk, True)
    _state["ups"].append([vk, hold_ticks])


def pump_ups():
    for item in list(_state["ups"]):
        item[1] -= 1
        if item[1] <= 0:
            inject_key(item[0], False)
            _state["ups"].remove(item)


# ---------------- 抓帧 ----------------
def make_cam(tag, loc, rot, res=(1280, 720), fov=95.0):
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
    comp.fov_angle = fov
    return cap


def prepare_capture():
    """编辑期放抓帧相机：观察位 + 贴身近景（用来看枪）。"""
    try:
        eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
        for a in eas.get_all_level_actors():
            if any(t in list(a.tags) for t in ("ow_cap", "ow_pov", "ow_guncam", "ow_viewcam")):
                eas.destroy_actor(a)
        make_cam("ow_guncam", unreal.Vector(6300.0, -2500.0, 300.0),
                 unreal.Rotator(0, 0, 0), (1280, 720), 55.0)
        make_cam("ow_viewcam", unreal.Vector(6300.0, -2500.0, 300.0),
                 unreal.Rotator(0, 0, 0), (1600, 900), 90.0)
        log("抓帧相机已就位（观察 + 玩家视角 + 持枪近景）")
    except Exception as e:
        log("抓帧相机准备失败: %r" % (e,))


def do_capture():
    """抓玩家真正看到的画面：把相机摆到玩家相机位置再渲染一张。"""
    s = _state
    s["shots"] += 1
    try:
        eu = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
        gw = eu.get_game_world()
        caps = list(unreal.GameplayStatics.get_all_actors_with_tag(gw, "ow_viewcam"))
        cm = unreal.GameplayStatics.get_player_camera_manager(gw, 0)
        if not caps or not cm:
            log("玩家视角抓帧：找不到相机")
            return
        cap = caps[0]
        cap.set_actor_location(cm.get_camera_location(), False, False)
        cap.set_actor_rotation(cm.get_camera_rotation(), False)
        comp = cap.capture_component2d
        try:
            comp.fov_angle = cm.get_fov()
        except Exception:
            pass
        comp.capture_scene()
        rt = comp.texture_target
        if rt:
            unreal.RenderingLibrary.export_render_target(
                gw, rt, OUT, "pov_%02d.png" % s["shots"])
            log("玩家视角抓帧 %02d" % s["shots"])
    except Exception as e:
        log("玩家视角抓帧失败: %r" % (e,))


def capture_gun():
    """把近景相机摆到握把右前方，抓一张能看清枪的图。"""
    s = _state
    s["gunshots"] += 1
    try:
        eu = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
        gw = eu.get_game_world()
        caps = list(unreal.GameplayStatics.get_all_actors_with_tag(gw, "ow_guncam"))
        import ow_game
        g = ow_game._game
        if not g.pmesh or not caps:
            log("近景抓帧：找不到角色网格或相机")
            return
        cap = caps[0]
        base = g.pmesh.get_socket_location("HandGrip_R")
        yaw = g.pawn.get_actor_rotation().yaw
        ang = math.radians(yaw + 55.0)
        loc = unreal.Vector(base.x + math.cos(ang) * 110.0,
                            base.y + math.sin(ang) * 110.0, base.z + 25.0)
        rot = MATH.find_look_at_rotation(loc, base)
        cap.set_actor_location(loc, False, False)
        cap.set_actor_rotation(rot, False)
        comp = cap.capture_component2d
        comp.fov_angle = 70.0
        comp.capture_scene()
        rt = comp.texture_target
        if rt:
            unreal.RenderingLibrary.export_render_target(
                gw, rt, OUT, "gun_%02d.png" % s["gunshots"])
            log("近景抓帧 %02d" % s["gunshots"])
    except Exception as e:
        log("近景抓帧失败: %r" % (e,))


def report_gun():
    try:
        import ow_game
        g = ow_game._game
        if not g.pmesh:
            log("GUN 没有玩家网格")
            return
        base = g.pmesh.get_socket_location("HandGrip_R")
        idx = g.weapons.index
        parts = g.guns.get(idx) or []
        log("GUN 当前=%d 零件=%d 握把=(%.0f,%.0f,%.0f) 身体偏移=%.1f°" % (
            idx, len(parts), base.x, base.y, base.z, g.body_offset()))
        try:
            cl = g.cam.get_camera_location()
            pl = g.pawn.get_actor_location()
            log("GUN 相机距角色=%.0f 相机=(%.0f,%.0f,%.0f)" % (
                math.sqrt((cl.x - pl.x) ** 2 + (cl.y - pl.y) ** 2 + (cl.z - pl.z) ** 2),
                cl.x, cl.y, cl.z))
        except Exception:
            pass
        try:
            fwd = MATH.get_forward_vector(g.gun_rot())
            log("GUN 枪口方向=(%.2f,%.2f,%.2f)" % (fwd.x, fwd.y, fwd.z))
        except Exception:
            pass
        try:
            ay = g.pawn.get_actor_rotation().yaw
            cy = g.pc.get_control_rotation().yaw
            log("GUN 角色朝向=%.1f 控制朝向=%.1f 差=%.1f" % (ay, cy, ((ay - cy + 180) % 360) - 180))
        except Exception as e:
            log("GUN 朝向读取失败: %r" % (e,))
        for a in parts[:4]:
            try:
                l = a.get_actor_location()
                d = l - base
                n = math.sqrt(d.x * d.x + d.y * d.y + d.z * d.z)
                try:
                    hid = a.get_editor_property("hidden")
                except Exception:
                    hid = "?"
                log("   %s 距握把=%.0f 缩放=(%.2f,%.2f,%.2f) 隐藏=%s" % (
                    a.get_actor_label(), n, a.get_actor_scale3d().x,
                    a.get_actor_scale3d().y, a.get_actor_scale3d().z, hid))
            except Exception as e:
                log("   零件读取失败: %r" % (e,))
    except Exception as e:
        log("GUN 报告失败: %r" % (e,))


def diagnose_once():
    """进 PIE 后做一次诊断：射线返回结构 + 键鼠读取接口 + 玩家相机链路。"""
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
        log("DIAG hit=%s" % ("有" if hit else "无"))
        for kn in ("One", "Two", "Three", "R", "LeftMouseButton"):
            try:
                k = unreal.Key()
                k.set_editor_property("key_name", kn)
                log("DIAG key %s -> is_down=%s" % (kn, pc.is_input_key_down(k) if pc else "no pc"))
            except Exception as e:
                log("DIAG key %s 读取失败: %r" % (kn, e))

        # 相机链路：谁在驱动镜头
        try:
            log("DIAG pawn=%s" % pawn.get_class().get_name())
            comps = list(pawn.get_components_by_class(unreal.ActorComponent))
            for c in comps:
                cn = c.get_class().get_name()
                if cn not in ("SpringArmComponent", "CameraComponent", "SkeletalMeshComponent",
                              "CapsuleComponent", "CharacterMovementComponent"):
                    continue
                extra = ""
                try:
                    if cn == "SpringArmComponent":
                        extra = " arm_len=%.0f socket=%s" % (
                            c.get_editor_property("target_arm_length"),
                            c.get_editor_property("socket_offset"))
                    if cn == "CameraComponent":
                        extra = " fov=%.0f" % c.get_editor_property("field_of_view")
                except Exception as e:
                    extra = " (属性读取失败 %r)" % (e,)
                try:
                    parent = c.get_attach_parent()
                    pname = parent.get_name() if parent else "-"
                except Exception:
                    pname = "?"
                log("DIAG comp %s name=%s parent=%s%s" % (cn, c.get_name(), pname, extra))
            cm = unreal.GameplayStatics.get_player_camera_manager(gw, 0)
            vt = cm.get_view_target()
            log("DIAG view_target=%s cam=(%.0f,%.0f,%.0f)" % (
                vt.get_class().get_name() if vt else "None",
                cm.get_camera_location().x, cm.get_camera_location().y,
                cm.get_camera_location().z))
        except Exception as e:
            log("DIAG 相机链路失败: %r" % (e,))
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


def game_state():
    try:
        import ow_game
        g = ow_game._game
        return ("枪=%s 弹药=%s hp=%.0f 击杀=%d 射击=%d 命中=%d 存活=%d 区域=%s 动画=%s" % (
            g.weapons.cfg["name"], g.weapons.ammo, g.hp, g.kills, g.shots, g.hits,
            sum(1 for z in g.zombies if z["alive"]), g.zone_name, g._p_anim))
    except Exception as e:
        return "状态读取失败: %r" % (e,)


def step(name, el, t, fn):
    """到点执行一次。"""
    s = _state
    if el > t and not s["steps"].get(name):
        s["steps"][name] = True
        try:
            fn()
        except Exception as e:
            log("步骤 %s 失败: %r" % (name, e))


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
        if s.get("shotmode"):
            # 真窗口验证：不注入任何键鼠，只把镜头放平、等画面稳定后结束
            try:
                import ow_game
                g = ow_game._game
                g.auto_fire = False
                g.passive_zombies = not s.get("zshot")
                if s.get("zshot"):
                    # 僵尸近景验证：把前几只挪到玩家面前，并让玩家打不死
                    g.hp = 100000.0
                    if not s.get("zplaced"):
                        s["zplaced"] = True
                        try:
                            pl = g.pawn.get_actor_location()
                            r = g.pc.get_control_rotation()
                            fwd = unreal.MathLibrary.get_forward_vector(r)
                            right = unreal.MathLibrary.get_right_vector(r)
                            zs = [z for z in g.zombies if z["alive"]][:5]
                            for k, z in enumerate(zs):
                                # 高度沿用僵尸在关卡里的原始落地高度，避免摆到半空
                                gz = z["actor"].get_actor_location().z
                                loc = pl + fwd * (620.0 + k * 150.0) + right * ((-1) ** k * (150.0 + k * 30.0))
                                z["actor"].set_actor_location(
                                    unreal.Vector(loc.x, loc.y, gz), False, False)
                            log("僵尸近景验证：已摆放 %d 只（地面 z=%.0f，玩家 z=%.0f）" % (
                                len(zs), zs[0]["actor"].get_actor_location().z if zs else 0, pl.z))
                        except Exception as e:
                            log("摆放僵尸失败: %r" % (e,))
                    # 分阶段触发受击 / 死亡，验证这两类动画和部件同步
                    if el > 7.0 and not s.get("zhit"):
                        s["zhit"] = True
                        try:
                            pl = g.pawn.get_actor_location()
                            zs = [z for z in g.zombies if z["alive"]]
                            zs.sort(key=lambda z: (z["actor"].get_actor_location() - pl).length())
                            if zs:
                                z = zs[0]
                                z["stagger"] = 0.34
                                g.set_anim(z, "hit", False)
                                z["state"] = "hit"
                                z["st_t"] = 0.0
                                log("受击验证：%s 类型=%s" % (z["actor"].get_actor_label(), z.get("type")))
                        except Exception as e:
                            log("受击验证失败: %r" % (e,))
                    if el > 10.0 and not s.get("zkill"):
                        s["zkill"] = True
                        try:
                            # 挑离玩家最远的那只（刚围上来、站在画面边上），倒下和消失都看得清
                            pl = g.pawn.get_actor_location()
                            zs = [z for z in g.zombies if z["alive"]
                                  and (z["actor"].get_actor_location() - pl).length() < 700.0]
                            zs.sort(key=lambda z: -(z["actor"].get_actor_location() - pl).length())
                            if zs:
                                g.kill_zombie(zs[0])
                                log("死亡验证：%s 类型=%s 部件=%d" % (
                                    zs[0]["actor"].get_actor_label(), zs[0].get("type"),
                                    len(zs[0].get("parts", []))))
                        except Exception as e:
                            log("死亡验证失败: %r" % (e,))
                if not s.get("lvl"):
                    s["lvl"] = True
                    g.freeze_aim = True
                    r = g.pc.get_control_rotation()
                    s["base_yaw"] = r.yaw
                    log("真窗口模式：镜头放平 yaw=%.1f" % r.yaw)
                # 缓慢环视一圈，方便从玩家视角检查周围建筑（僵尸近景模式不转镜头，盯着它们看）
                try:
                    g.pc.set_control_rotation(unreal.Rotator(
                        0.0, 0.0, s.get("base_yaw", 0.0) + (0.0 if s.get("zshot") else el * 18.0)))
                except Exception:
                    pass
            except Exception as e:
                log("真窗口模式设置失败: %r" % (e,))
            if el > 4.0 and not s.get("shot1"):
                s["shot1"] = True
                report_gun()
                log("真窗口状态 " + game_state())
            if el > 9.0 and not s.get("sw1"):
                s["sw1"] = True
                try:
                    import ow_game
                    ow_game._game.switch_to(1)
                    log("真窗口切枪 -> 1")
                except Exception as e:
                    log("真窗口切枪失败: %r" % (e,))
            if el > 15.0 and not s.get("sw2"):
                s["sw2"] = True
                try:
                    import ow_game
                    ow_game._game.switch_to(2)
                    log("真窗口切枪 -> 2")
                except Exception as e:
                    log("真窗口切枪失败: %r" % (e,))
            if el > 26.0:
                log("真窗口自测结束 " + game_state())
                end_play()
                s["phase"] = "done"
                s["t0"] = now
            return True
        if s.get("stuck"):
            # 绕障验证：玩家躲到 0 号楼南侧，僵尸放到北侧，直线被整栋楼挡住，
            # 看它能不能自己绕到玩家身边（而不是穿墙或者原地抖动）
            try:
                import ow_game
                g = ow_game._game
                g.auto_fire = False
                g.kb.guard = False
                g.freeze_aim = True
                if el > 2.0 and not s.get("stk_set"):
                    s["stk_set"] = True
                    g.hp = 100000.0
                    g.pawn.set_actor_location(
                        unreal.Vector(11500.0, -1250.0, 95.0), False, False)
                    zs = [z for z in g.zombies if z["alive"]]
                    for k, z in enumerate(zs):
                        if k == 0:
                            z["actor"].set_actor_location(
                                unreal.Vector(11500.0, 1250.0, 100.0), False, False)
                            s["stk_z"] = z
                        else:
                            # 其余的挪到看不见的地方去，只留一只在场上
                            z["actor"].set_actor_location(
                                unreal.Vector(-30000.0 - k * 300.0, 30000.0, 100.0), False, False)
                    s["stk_log"] = 0.0
                    log("绕障验证：玩家=(11500,-1250) 僵尸=(11500,1250) 楼占 x 9733..11733 y -1000..1000")
                z = s.get("stk_z")
                if z and el - s["stk_log"] > 2.0:
                    s["stk_log"] = el
                    zl = z["actor"].get_actor_location()
                    pl = g.pawn.get_actor_location()
                    log("绕障 t=%.0fs 僵尸=(%.0f,%.0f) 距离=%.0f 状态=%s 绕行=%s" % (
                        el, zl.x, zl.y, math.hypot(zl.x - pl.x, zl.y - pl.y), z["state"],
                        "是" if z["avoid_t"] > 0 else "否"))
                    if not s.get("stk_diag"):
                        s["stk_diag"] = True
                        try:
                            org = zl + unreal.Vector(0, 0, 70.0)
                            ign = [z["actor"]] + z.get("parts", [])
                            raw = g.trace(org, org + unreal.Vector(0, -1, 0) * 400.0,
                                          normal=True, ignore_more=ign)
                            wa = raw[1]
                            log("绕障诊断 world=%s raw距离=%s 物体=%s 在僵尸表里=%s free=%.0f" % (
                                g.world.get_name() if g.world else "无", raw[0],
                                wa.get_actor_label() if wa else "无",
                                g._zmap.get(wa) is not None,
                                g.free_dist(org, unreal.Vector(0, -1, 0), 230.0, ign)))
                        except Exception as e:
                            log("绕障诊断失败: %r" % (e,))
            except Exception as e:
                log("绕障验证失败: %r" % (e,))
            if el > 38.0:
                log("绕障验证结束 " + game_state())
                end_play()
                s["phase"] = "done"
                s["t0"] = now
            return True
        if not s.get("diag"):
            s["diag"] = True
            diagnose_once()
            try:
                import ow_game
                g = ow_game._game
                # 自测：关掉自动开火与前台守卫，改用真实注入事件驱动
                # （-owhead 例外：无窗口模式下注入的键鼠收不到，只能靠运行时自己瞄准头部开火）
                g.auto_fire = bool(s.get("head"))
                g.kb.guard = False
                log("自测模式：auto_fire=False guard=False win32=%s" % g.kb.ok)
            except Exception as e:
                log("自测设置失败: %r" % (e,))

        def lmb_down():
            inject_mouse(True, True)

        def lmb_up():
            inject_mouse(True, False)
            log("STATE " + game_state())

        def key2():
            tap(0x32)

        def key3():
            tap(0x33)

        def key1():
            tap(0x31)

        def gunshot():
            report_gun()
            capture_gun()

        def baseline():
            log("基线 " + game_state())

        def level_aim():
            """把准星放平，模拟玩家正常平视时的画面。"""
            try:
                import ow_game
                g = ow_game._game
                g.freeze_aim = True
                r = g.pc.get_control_rotation()
                g.pc.set_control_rotation(unreal.Rotator(0.0, 0.0, r.yaw))
                log("准星放平 yaw=%.1f" % r.yaw)
            except Exception as e:
                log("放平失败: %r" % (e,))

        def level_shot():
            report_gun()
            do_capture()
            capture_gun()

        def unfreeze():
            try:
                import ow_game
                ow_game._game.freeze_aim = False
            except Exception:
                pass

        def sw(idx):
            def _do():
                try:
                    import ow_game
                    ow_game._game.switch_to(idx)
                    log("直接切枪 -> %d" % idx)
                except Exception as e:
                    log("直接切枪失败: %r" % (e,))
            return _do

        # 等角色落地、相机接管之后，再给三把枪各拍一张干净的平视画面
        step("lvl", el, 2.6, level_aim)
        step("shotA", el, 3.2, level_shot)
        step("swB", el, 3.6, sw(1))
        step("shotB", el, 4.2, level_shot)
        step("swC", el, 4.6, sw(2))
        step("shotC", el, 5.2, level_shot)
        step("swA", el, 5.6, sw(0))
        step("unfrz", el, 5.8, unfreeze)

        step("base", el, 6.0, baseline)
        pump_ups()
        step("lmb1d", el, 6.5, lmb_down)
        step("shot1", el, 7.5, gunshot)
        step("lmb1u", el, 8.0, lmb_up)
        step("k2", el, 8.5, key2)
        step("lmb2d", el, 9.5, lmb_down)
        step("shot2", el, 10.5, gunshot)
        step("lmb2u", el, 11.0, lmb_up)
        step("k3", el, 11.5, key3)
        step("lmb3d", el, 12.5, lmb_down)
        step("shot3", el, 13.5, gunshot)
        step("lmb3u", el, 14.0, lmb_up)
        step("k1", el, 15.0, key1)
        step("shot4", el, 16.0, gunshot)
        step("final", el, 17.0, lambda: log("结束状态 " + game_state()))

        s["cap_t"] += dt
        if s["cap_t"] > 4.0:
            s["cap_t"] = 0.0
            do_capture()

        if el > 18.5:
            log("自测结束 " + game_state())
            end_play()
            s["phase"] = "done"
            s["t0"] = now
    elif s["phase"] == "done":
        if el > 2.0 and not s.get("quit"):
            s["quit"] = True
            for fn in ("quit_editor", "quit_game"):
                try:
                    getattr(unreal.SystemLibrary, fn)()
                    log("已调用 %s" % fn)
                    break
                except Exception as e:
                    log("%s 失败: %r" % (fn, e))
            try:
                unreal.SystemLibrary.execute_console_command(None, "QUIT_EDITOR")
            except Exception:
                pass
    return True


def start():
    cmd = ""
    try:
        cmd = unreal.SystemLibrary.get_command_line() or ""
    except Exception:
        pass
    if "owtest" not in cmd and "owshot" not in cmd and "owzshot" not in cmd and "owstuck" not in cmd:
        return
    _state["shotmode"] = "owshot" in cmd or "owzshot" in cmd
    _state["zshot"] = "owzshot" in cmd
    _state["head"] = "owhead" in cmd
    _state["stuck"] = "owstuck" in cmd
    log("自测启动 v0.3（真实输入注入） shotmode=%s" % _state["shotmode"])
    _state["handle"] = unreal.register_ticker_callback(tick)


start()
