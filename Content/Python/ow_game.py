# -*- coding: utf-8 -*-
"""OW 末日探索 —— 运行时玩法（纯 Python 驱动，无需编译）

设计要点：
- 编辑期关卡里已经摆好敌人/曳光弹/枪口闪光/枪模型，运行时只按 tag 找它们并驱动。
- 每帧从 FTSTicker 回调里跑：读输入 → 开枪 → 伤害 → 敌人追击 → HUD。
- 不改任何 .uasset，关卡本身保持纯数据。
"""
import unreal
import math
import time

TAG_ZOMBIE = "ow_zombie"
TAG_TRACER = "ow_tracer"
TAG_MUZZLE = "ow_muzzle"
TAG_GUN = "ow_gun"

LOG_PATH = r"D:\_workspace\_scratch\ow_runtime.log"

# ---------------- 武器表 ----------------
WEAPONS = [
    {
        "name": "手枪 M9", "dmg": 26.0, "rpm": 300.0, "mag": 12, "reserve_max": 96,
        "spread": 0.7, "range": 9000.0, "auto": False, "pellets": 1,
        "reload": 1.35, "shake": 0.5,
    },
    {
        "name": "突击步枪 AK", "dmg": 17.0, "rpm": 680.0, "mag": 30, "reserve_max": 210,
        "spread": 1.1, "range": 16000.0, "auto": True, "pellets": 1,
        "reload": 2.1, "shake": 0.7,
    },
    {
        "name": "霰弹枪 M870", "dmg": 9.0, "rpm": 75.0, "mag": 6, "reserve_max": 48,
        "spread": 4.2, "range": 4500.0, "auto": False, "pellets": 8,
        "reload": 2.6, "shake": 1.4,
    },
]

ZOMBIE_HP = 100.0
ZOMBIE_SPEED = 165.0        # cm/s
ZOMBIE_AGGRO = 2000.0       # cm
ZOMBIE_ATTACK_RANGE = 175.0
ZOMBIE_ATTACK_CD = 1.45
ZOMBIE_ATTACK_DMG = 5.0

ANIM = {
    "idle": "/Game/Characters/Mannequins/Anims/Unarmed/MM_Idle.MM_Idle",
    "run": "/Game/Characters/Mannequins/Anims/Unarmed/Jog/MF_Unarmed_Jog_Fwd.MF_Unarmed_Jog_Fwd",
    "attack": "/Game/Characters/Mannequins/Anims/Unarmed/Attack/MM_Attack_01.MM_Attack_01",
    "death": "/Game/Characters/Mannequins/Anims/Death/MM_Death_Front_01.MM_Death_Front_01",
}

try:
    MATH = unreal.MathLibrary
except Exception:
    MATH = unreal.KismetMathLibrary


def vlen(v):
    return math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z)


def vnorm(v):
    n = vlen(v)
    if n < 1e-4:
        return unreal.Vector(1.0, 0.0, 0.0)
    return unreal.Vector(v.x / n, v.y / n, v.z / n)


_log_fp = None


def log(msg):
    global _log_fp
    try:
        if _log_fp is None:
            _log_fp = open(LOG_PATH, "a", encoding="utf-8")
        _log_fp.write("%s %s\n" % (time.strftime("%H:%M:%S"), msg))
        _log_fp.flush()
    except Exception:
        pass


class WeaponState(object):
    def __init__(self):
        self.index = 1
        self.ammo = [w["mag"] for w in WEAPONS]
        self.reserve = [w["reserve_max"] for w in WEAPONS]
        self.cooldown = 0.0
        self.reloading = 0.0
        self.reload_slot = -1

    @property
    def cfg(self):
        return WEAPONS[self.index]


class Game(object):
    def __init__(self):
        self.world = None
        self.pawn = None
        self.pc = None
        self.cam = None
        self.weapons = WeaponState()
        self.hp = 100.0
        self.dead = False
        self.spawn_point = unreal.Vector(6200.0, -2600.0, 260.0)
        self.zombies = []          # [{actor, hp, alive, cd, ground_t}]
        self.tracers = []
        self.muzzles = []
        self.gun = None
        self.gun_attached = False
        self.tracer_idx = 0
        self.muzzle_until = 0.0
        self.tracer_until = 0.0
        self._tracer_live = []
        self.kills = 0
        self.shots = 0
        self.hits = 0
        self._ready = False
        self._last_ground = 0.0
        self._anim_cache = {}
        self._key_cache = {}
        self._self_test = False
        self._self_test_t = 0.0
        self._log_t = 0.0
        self._since_hurt = 99.0

    # ---------- 工具 ----------
    def key(self, name):
        if name not in self._key_cache:
            k = unreal.Key()
            k.set_editor_property("key_name", name)
            self._key_cache[name] = k
        return self._key_cache[name]

    def down(self, name):
        if not self.pc:
            return False
        try:
            return bool(self.pc.is_input_key_down(self.key(name)))
        except Exception:
            return False

    def anim(self, key):
        if key not in self._anim_cache:
            self._anim_cache[key] = unreal.load_asset(ANIM[key])
        return self._anim_cache[key]

    def find_by_tag(self, tag):
        try:
            return list(unreal.GameplayStatics.get_all_actors_with_tag(self.world, tag))
        except Exception:
            return []

    # ---------- 会话 ----------
    def bind_world(self, world):
        self.world = world
        gs = unreal.GameplayStatics
        self.pc = gs.get_player_controller(world, 0)
        self.pawn = gs.get_player_pawn(world, 0)
        self.cam = gs.get_player_camera_manager(world, 0)
        if not self.pawn or not self.cam:
            return False

        self.spawn_point = self.pawn.get_actor_location()

        self.zombies = []
        for a in self.find_by_tag(TAG_ZOMBIE):
            self.zombies.append({"actor": a, "hp": ZOMBIE_HP, "alive": True,
                                 "cd": 0.0, "ground_t": 0.0, "dying": 0.0})
        self.tracers = self.find_by_tag(TAG_TRACER)
        self.muzzles = self.find_by_tag(TAG_MUZZLE)
        guns = self.find_by_tag(TAG_GUN)
        self.gun = guns[0] if guns else None

        for a in self.tracers + self.muzzles:
            try:
                a.set_actor_hidden_in_game(True)
            except Exception:
                pass

        self.attach_gun()
        self.weapons = WeaponState()
        self.hp = 100.0
        self.dead = False
        self.kills = 0
        self.shots = 0
        self.hits = 0
        self._st_t = 0.0
        try:
            self._self_test = "owtest" in (unreal.SystemLibrary.get_command_line() or "")
        except Exception:
            self._self_test = False
        self._ready = True
        try:
            unreal.SystemLibrary.print_string(
                self.world,
                "WASD 移动 · 鼠标瞄准 · 左键开火 · R 换弹 · 1/2/3 换枪",
                True, False, unreal.LinearColor(1.0, 0.92, 0.55, 1.0), 9.0, "ow_hint")
        except Exception:
            pass
        log("会话开始 敌人=%d 曳光弹=%d 出生点=(%.0f,%.0f,%.0f)" % (
            len(self.zombies), len(self.tracers),
            self.spawn_point.x, self.spawn_point.y, self.spawn_point.z))
        return True

    def attach_gun(self):
        if not self.gun or self.gun_attached:
            return
        try:
            mesh = self.pawn.get_component_by_class(unreal.SkeletalMeshComponent)
            if not mesh:
                return
            self.gun.attach_to_component(
                mesh, "hand_r", unreal.AttachmentRule.SNAP_TO_TARGET,
                unreal.AttachmentRule.SNAP_TO_TARGET, unreal.AttachmentRule.SNAP_TO_TARGET, False)
            # 吸附会重置缩放，这里重新给尺寸和朝向，避免变成一米大方块挡住角色
            try:
                self.gun.set_actor_scale3d(unreal.Vector(0.05, 0.05, 0.26))
                self.gun.set_actor_relative_location(unreal.Vector(0.0, 0.0, -4.0), False, False)
                self.gun.set_actor_relative_rotation(unreal.Rotator(0.0, 0.0, 0.0), False, False)
            except Exception as e:
                log("枪械微调失败: %r" % (e,))
            self.gun_attached = True
            log("武器已挂到右手")
        except Exception as e:
            log("挂武器失败: %r" % (e,))

    def reset(self):
        self._ready = False
        self.world = None
        self.pawn = None
        self.pc = None
        self.cam = None
        self.zombies = []
        self.tracers = []
        self.muzzles = []
        self.gun = None
        self.gun_attached = False

    # ---------- 战斗 ----------
    def muzzle_pos(self):
        try:
            return self.pawn.get_actor_location() + unreal.Vector(0, 0, 62)
        except Exception:
            return self.pawn.get_actor_location()

    def pick_target(self, cam_loc, aim, cfg):
        """沿瞄准方向找一个锥体内的敌人，返回 (敌人字典或 None, 命中点)。"""
        best = None
        best_score = 1e9
        cone = math.radians(max(1.2, cfg["spread"] * 1.6))
        for z in self.zombies:
            if not z["alive"]:
                continue
            a = z["actor"]
            zp = a.get_actor_location() + unreal.Vector(0, 0, 88.0)
            d = zp - cam_loc
            dist = vlen(d)
            if dist < 50.0 or dist > cfg["range"]:
                continue
            n = vnorm(d)
            dot = n.x * aim.x + n.y * aim.y + n.z * aim.z
            if dot <= 0.0:
                continue
            ang = math.acos(max(-1.0, min(1.0, dot)))
            if ang > cone:
                continue
            if dist < best_score:
                best_score = dist
                best = (z, zp)
        return best

    def fire(self):
        w = self.weapons
        cfg = w.cfg
        if w.reloading > 0 or w.cooldown > 0:
            return
        if w.ammo[w.index] <= 0:
            self.start_reload()
            return
        w.ammo[w.index] -= 1
        w.cooldown = 60.0 / cfg["rpm"]
        self.shots += 1

        cam_loc = self.cam.get_camera_location()
        cam_rot = self.cam.get_camera_rotation()
        fwd = MATH.get_forward_vector(cam_rot)
        right = MATH.get_right_vector(cam_rot)
        up = MATH.get_up_vector(cam_rot)

        import random
        impact = None
        hit_any = False
        for p in range(cfg["pellets"]):
            spread = math.radians(cfg["spread"])
            dx = math.tan(spread) * (0.6 if cfg["pellets"] > 1 else 1.0)
            off_r = random.uniform(-dx, dx)
            off_u = random.uniform(-dx, dx)
            aim = vnorm(fwd + right * off_r + up * off_u)
            pick = self.pick_target(cam_loc, aim, cfg)
            if pick:
                z, point = pick
                z["hp"] -= cfg["dmg"]
                hit_any = True
                if z["hp"] <= 0:
                    self.kill_zombie(z)
                if impact is None:
                    impact = point
            elif impact is None and p == 0:
                impact = cam_loc + aim * cfg["range"]

        if impact:
            self.show_tracer(self.muzzle_pos(), impact)
        self.flash_muzzle()
        if hit_any:
            self.hits += 1

        if impact:
            self.show_tracer(self.muzzle_pos(), impact)
        self.flash_muzzle()
        if hit_any:
            self.hits += 1

    def zombie_hit(self, actor, dmg):
        for z in self.zombies:
            if z["actor"] == actor and z["alive"]:
                z["hp"] -= dmg
                if z["hp"] <= 0:
                    self.kill_zombie(z)
                return True
        return False

    def kill_zombie(self, z):
        z["alive"] = False
        z["dying"] = 2.4
        self.kills += 1
        try:
            comp = z["actor"].skeletal_mesh_component
            comp.play_animation(self.anim("death"), False)
        except Exception:
            pass

    def start_reload(self):
        w = self.weapons
        cfg = w.cfg
        if w.reloading > 0 or w.ammo[w.index] >= cfg["mag"] or w.reserve[w.index] <= 0:
            return
        w.reloading = cfg["reload"]
        w.reload_slot = w.index

    def finish_reload(self):
        w = self.weapons
        i = w.reload_slot
        if i < 0:
            return
        cfg = WEAPONS[i]
        need = cfg["mag"] - w.ammo[i]
        take = min(need, w.reserve[i])
        w.ammo[i] += take
        w.reserve[i] -= take
        w.reload_slot = -1

    def show_tracer(self, start, end):
        if not self.tracers:
            return
        a = self.tracers[self.tracer_idx % len(self.tracers)]
        self.tracer_idx += 1
        vec = end - start
        dist = vlen(vec)
        if dist < 10:
            return
        try:
            mid = start + vec * 0.5
            rot = MATH.find_look_at_rotation(start, end)
            a.set_actor_rotation(rot, False)
            a.set_actor_location(mid, False, False)
            a.set_actor_scale3d(unreal.Vector(0.022, 0.022, max(0.3, dist / 100.0)))
            a.set_actor_hidden_in_game(False)
            self._tracer_live.append({"actor": a, "until": time.time() + 0.04})
        except Exception:
            pass

    def update_fx(self, now):
        keep = []
        for t in self._tracer_live:
            if now > t["until"]:
                try:
                    t["actor"].set_actor_hidden_in_game(True)
                except Exception:
                    pass
            else:
                keep.append(t)
        self._tracer_live = keep
        if self.muzzle_until and now > self.muzzle_until:
            try:
                self._active_muzzle.set_actor_hidden_in_game(True)
            except Exception:
                pass
            self.muzzle_until = 0.0

    def flash_muzzle(self):
        if not self.muzzles:
            return
        a = self.muzzles[0]
        try:
            a.set_actor_location(self.muzzle_pos(), False, False)
            a.set_actor_hidden_in_game(False)
            self.muzzle_until = time.time() + 0.045
            self._active_muzzle = a
        except Exception:
            pass

    # ---------- 敌人 ----------
    def update_zombies(self, dt, player_loc):
        for z in self.zombies:
            if not z["alive"]:
                if z["dying"] > 0:
                    z["dying"] -= dt
                    if z["dying"] <= 0:
                        try:
                            z["actor"].set_actor_hidden_in_game(True)
                        except Exception:
                            pass
                continue

            a = z["actor"]
            loc = a.get_actor_location()
            delta = player_loc - loc
            dist = vlen(delta)
            if dist > ZOMBIE_AGGRO:
                continue

            z["cd"] = max(0.0, z["cd"] - dt)
            if dist > ZOMBIE_ATTACK_RANGE:
                flat = unreal.Vector(delta.x, delta.y, 0.0)
                n = vnorm(flat)
                step = ZOMBIE_SPEED * dt
                new_loc = loc + n * step
                try:
                    a.set_actor_location(new_loc, False, False)
                    yaw = math.degrees(math.atan2(delta.y, delta.x))
                    a.set_actor_rotation(unreal.Rotator(0.0, 0.0, yaw), False)
                except Exception:
                    pass
            elif z["cd"] <= 0:
                z["cd"] = ZOMBIE_ATTACK_CD
                self.hp -= ZOMBIE_ATTACK_DMG
                self._since_hurt = 0.0
                try:
                    z["actor"].skeletal_mesh_component.play_animation(self.anim("attack"), False)
                except Exception:
                    pass
                if self.hp <= 0:
                    self.player_die()

    def player_die(self):
        if self.dead:
            return
        self.dead = True
        self.hp = 0.0
        log("玩家阵亡 击杀=%d" % self.kills)

    def respawn(self):
        self.hp = 100.0
        self.dead = False
        try:
            self.pawn.set_actor_location(self.spawn_point, False, False)
            self.pawn.set_actor_rotation(unreal.Rotator(0.0, -90.0, 0.0), False)
        except Exception:
            pass
        log("玩家重生")

    # ---------- 主循环 ----------
    def hud(self):
        w = self.weapons
        cfg = w.cfg
        if self.dead:
            txt = "已阵亡 — 按 R 重生    击杀 %d" % self.kills
        elif w.reloading > 0:
            txt = "换弹中…  HP %d   %s   %d / %d" % (self.hp, cfg["name"], w.ammo[w.index], w.reserve[w.index])
        else:
            txt = "HP %d   %s   %d / %d   僵尸 %d   [1/2/3 换枪  R 换弹]" % (
                self.hp, cfg["name"], w.ammo[w.index], w.reserve[w.index],
                sum(1 for z in self.zombies if z["alive"]))
        try:
            unreal.SystemLibrary.print_string(self.world, txt, True, False,
                                              unreal.LinearColor(0.85, 1.0, 0.75, 1.0), 0.25, "ow_hud")
            unreal.SystemLibrary.print_string(
                self.world, "+", True, False,
                unreal.LinearColor(1.0, 1.0, 1.0, 0.85), 0.25, "ow_cross")
        except Exception:
            pass

    def tick(self, dt):
        if dt <= 0 or dt > 0.5:
            dt = 0.016
        eu = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
        world = eu.get_game_world()
        if not world:
            if self._ready:
                log("会话结束")
            self.reset()
            return
        if world != self.world:
            self.reset()
            if not self.bind_world(world):
                return

        if not self.pawn or not self.pawn.get_actor_location():
            self.pawn = unreal.GameplayStatics.get_player_pawn(world, 0)
            if not self.pawn:
                return

        # 曳光弹/枪口闪光回收
        now = time.time()
        self.update_fx(now)

        w = self.weapons
        w.cooldown = max(0.0, w.cooldown - dt)
        if w.reloading > 0:
            w.reloading -= dt
            if w.reloading <= 0:
                self.finish_reload()

        if self.down("One"):
            self.weapons.index = 0
        elif self.down("Two"):
            self.weapons.index = 1
        elif self.down("Three"):
            self.weapons.index = 2
        if self.down("R"):
            if self.dead:
                self.respawn()
            else:
                self.start_reload()

        # 脱战回血
        self._since_hurt += dt
        if not self.dead and self._since_hurt > 7.0 and self.hp < 100.0:
            self.hp = min(100.0, self.hp + 5.5 * dt)

        if self.dead:
            self.hud()
            return

        if self.down("LeftMouseButton"):
            cfg = w.cfg
            if cfg["auto"] or w.cooldown <= 0:
                self.fire()

        # 无窗口自测：自动瞄准最近的敌人并开火
        if self._self_test:
            self._st_t += dt
            near = None
            near_d = 1e9
            cam_loc = self.cam.get_camera_location()
            for z in self.zombies:
                if not z["alive"]:
                    continue
                zp = z["actor"].get_actor_location() + unreal.Vector(0, 0, 88.0)
                d = vlen(zp - cam_loc)
                if d < near_d:
                    near_d = d
                    near = zp
            if near is not None:
                try:
                    self.pc.set_control_rotation(MATH.find_look_at_rotation(cam_loc, near))
                except Exception:
                    pass
            if self._st_t >= 0.18:
                self._st_t = 0.0
                self.fire()

        self.update_zombies(dt, self.pawn.get_actor_location())
        self.hud()

        # 自测日志
        self._log_t += dt
        if self._log_t > 5.0:
            self._log_t = 0.0
            log("状态 hp=%.0f 弹药=%d/%d 射击=%d 命中=%d 击杀=%d 存活敌人=%d" % (
                self.hp, w.ammo[w.index], w.reserve[w.index], self.shots, self.hits, self.kills,
                sum(1 for z in self.zombies if z["alive"])))


_game = Game()
_handle = [None]


def _on_tick(dt):
    try:
        _game.tick(dt)
    except Exception as e:
        import traceback
        log("tick 异常: %r\\n%s" % (e, traceback.format_exc()))
    return True


def start():
    if _handle[0] is None:
        _handle[0] = unreal.register_ticker_callback(_on_tick)
        log("OW 运行时已启动")


def stop():
    if _handle[0] is not None:
        unreal.unregister_ticker_callback(_handle[0])
        _handle[0] = None


start()
