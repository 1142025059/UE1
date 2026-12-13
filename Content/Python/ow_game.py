# -*- coding: utf-8 -*-
"""OW 末日探索 —— 运行时玩法（纯 Python 驱动，无需编译）

v0.2 关键升级：
- 输入：键盘走 Win32 GetAsyncKeyState（不再依赖 PC 焦点路由，1/2/3/Q/R/E/Shift 稳定）
- 战斗：真实射线（line_trace_single），墙面挡子弹、爆头判定、命中点做曳光终点
- 敌人：状态机（追击/攻击前摇/受击硬直/死亡）+ 动画随机相位与速率 + 转头平滑 + 互相分离 + 绕障
- 手感：冲刺、机瞄收束、后坐力、命中反馈
- 探索：补给箱按 E 拾取，HUD 显示最近补给箱与当前区域
"""
import unreal
import math
import time
import random

TAG_ZOMBIE = "ow_zombie"
TAG_TRACER = "ow_tracer"
TAG_MUZZLE = "ow_muzzle"
TAG_GUN = "ow_gun"
TAG_ZONE = "OW_ZONE"
TAG_CRATE = "OW_Crate"

LOG_PATH = r"D:\_workspace\_scratch\ow_runtime.log"

# ---------------- 武器表 ----------------
WEAPONS = [
    {
        "name": "M9 手枪", "dmg": 26.0, "rpm": 320.0, "mag": 12, "reserve_max": 96,
        "spread": 0.55, "range": 9000.0, "auto": False, "pellets": 1,
        "reload": 1.25, "kick": 0.55, "scale": (0.040, 0.040, 0.130),
    },
    {
        "name": "AK 步枪", "dmg": 18.0, "rpm": 640.0, "mag": 30, "reserve_max": 210,
        "spread": 0.95, "range": 16000.0, "auto": True, "pellets": 1,
        "reload": 2.00, "kick": 0.42, "scale": (0.050, 0.050, 0.320),
    },
    {
        "name": "M870 霰弹枪", "dmg": 10.0, "rpm": 78.0, "mag": 6, "reserve_max": 48,
        "spread": 3.9, "range": 4500.0, "auto": False, "pellets": 8,
        "reload": 2.45, "kick": 1.35, "scale": (0.056, 0.056, 0.300),
    },
]

ZOMBIE_HP = 100.0
ZOMBIE_SPEED = 168.0
ZOMBIE_AGGRO = 2900.0
ZOMBIE_ATTACK_RANGE = 190.0
ZOMBIE_ATTACK_CD = 1.75
ZOMBIE_ATTACK_WINDUP = 0.42
ZOMBIE_ATTACK_DMG = 4.5
ZOMBIE_HIT_REACT = 0.34

ANIM = {
    "idle": "/Game/Characters/Mannequins/Anims/Unarmed/MM_Idle.MM_Idle",
    "run": "/Game/Characters/Mannequins/Anims/Unarmed/Jog/MF_Unarmed_Jog_Fwd.MF_Unarmed_Jog_Fwd",
    "walk": "/Game/Characters/Mannequins/Anims/Unarmed/MM_Walk_Fwd.MM_Walk_Fwd",
    "attack": "/Game/Characters/Mannequins/Anims/Unarmed/Attack/MM_Attack_01.MM_Attack_01",
    "attack2": "/Game/Characters/Mannequins/Anims/Unarmed/Attack/MM_Attack_02.MM_Attack_02",
    "hit": "/Game/Characters/Mannequins/Anims/Unarmed/Rifle/MM_HitReact_Front_01.MM_HitReact_Front_01",
    "death": "/Game/Characters/Mannequins/Anims/Death/MM_Death_Front_01.MM_Death_Front_01",
    "death2": "/Game/Characters/Mannequins/Anims/Death/MM_Death_Back_01.MM_Death_Back_01",
}

MATS = {
    "player": "/Game/OpenWorld/Materials/M_OW_T_Player.M_OW_T_Player",
    "player2": "/Game/OpenWorld/Materials/M_OW_SvLeather.M_OW_SvLeather",
    "zombie_a": "/Game/OpenWorld/Materials/M_OW_T_ZombieA.M_OW_T_ZombieA",
    "zombie_b": "/Game/OpenWorld/Materials/M_OW_T_ZombieB.M_OW_T_ZombieB",
    "zombie_c": "/Game/OpenWorld/Materials/M_OW_T_ZombieC.M_OW_T_ZombieC",
}

ZONES = [
    ("R04", 0.0, 0.0), ("C02", 23293.7, -86933.3), ("B00", 31058.3, -115911.1),
    ("I03", -154548.1, -41411.0), ("H01", -54352.0, 202844.4),
    ("W05", 172072.9, 245745.6), ("F07", 278511.7, -195016.0), ("M09", 78141.7, 443163.5),
]

try:
    MATH = unreal.MathLibrary
except Exception:
    MATH = unreal.KismetMathLibrary


# ---------------- 键盘（Win32 直读，绕开 PC 焦点问题） ----------------
VK = {
    "0": 0x30, "1": 0x31, "2": 0x32, "3": 0x33, "4": 0x34, "5": 0x35,
    "Q": 0x51, "E": 0x45, "R": 0x52, "F": 0x46, "G": 0x47, "T": 0x54,
    "SPACE": 0x20, "SHIFT": 0x10, "TAB": 0x09, "ESC": 0x1B, "V": 0x56,
    "N1": 0x61, "N2": 0x62, "N3": 0x63,
}


class Keyboard(object):
    def __init__(self):
        self.ok = False
        self._prev = {}
        self._user32 = None
        try:
            import ctypes
            self._user32 = ctypes.windll.user32
            self.ok = True
        except Exception:
            self.ok = False

    def down(self, name):
        if not self.ok:
            return False
        vk = VK.get(name)
        if vk is None:
            return False
        try:
            return bool(self._user32.GetAsyncKeyState(vk) & 0x8000)
        except Exception:
            return False

    def pressed(self, name):
        """边沿触发：按下瞬间只返回一次 True。"""
        d = self.down(name)
        was = self._prev.get(name, False)
        self._prev[name] = d
        return d and not was

    def clear(self):
        self._prev = {}


def vlen(v):
    return math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z)


def vnorm(v):
    n = vlen(v)
    if n < 1e-4:
        return unreal.Vector(1.0, 0.0, 0.0)
    return unreal.Vector(v.x / n, v.y / n, v.z / n)


def vrot(v, deg):
    """绕 Z 轴旋转向量。"""
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return unreal.Vector(v.x * c - v.y * s, v.x * s + v.y * c, v.z)


def yaw_of(delta):
    return math.degrees(math.atan2(delta.y, delta.x))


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
        self.index = 0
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
        self.kb = Keyboard()
        self.hp = 100.0
        self.dead = False
        self.spawn_point = unreal.Vector(6200.0, -2600.0, 260.0)
        self.zombies = []
        self._zmap = {}
        self.tracers = []
        self.muzzles = []
        self.gun = None
        self.gun_attached = False
        self.tracer_idx = 0
        self.muzzle_until = 0.0
        self._tracer_live = []
        self._active_muzzle = None
        self.kills = 0
        self.shots = 0
        self.hits = 0
        self.heads = 0
        self.looted = 0
        self.crates = []
        self.zones = []
        self.zone_name = ""
        self.crate_dist = -1.0
        self._ready = False
        self._anim_cache = {}
        self._key_cache = {}
        self._self_test = False
        self._st_t = 0.0
        self._log_t = 0.0
        self._scan_t = 0.0
        self._since_hurt = 99.0
        self._ads = False
        self._base_fov = 90.0
        self._hitmarker_until = 0.0
        self._switch_flash = 0.0
        self._recoil = 0.0

    # ---------- 工具 ----------
    def key(self, name):
        if name not in self._key_cache:
            k = unreal.Key()
            k.set_editor_property("key_name", name)
            self._key_cache[name] = k
        return self._key_cache[name]

    def ue_down(self, name):
        """UE 侧按键状态（鼠标用）。"""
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

    def apply_mat(self, actor, path, slot=0):
        try:
            m = unreal.load_asset(path)
            if not m:
                log("材质加载失败 %s" % path)
                return
            comp = None
            try:
                comp = actor.get_component_by_class(unreal.SkeletalMeshComponent)
            except Exception:
                comp = None
            if not comp:
                try:
                    comp = actor.skeletal_mesh_component
                except Exception:
                    comp = None
            if comp:
                comp.set_material(slot, m)
                if path not in getattr(self, "_mat_logged", set()):
                    self._mat_logged = getattr(self, "_mat_logged", set())
                    self._mat_logged.add(path)
                    try:
                        cur = comp.get_material(slot)
                        log("材质 %s -> 实际 %s" % (path.split(".")[-1],
                                                cur.get_path_name().split(".")[-1] if cur else "None"))
                    except Exception as e:
                        log("材质校验失败: %r" % (e,))
            else:
                log("找不到骨骼网格 %s" % (actor.get_actor_label() or "?"))
        except Exception as e:
            log("材质设置失败: %r" % (e,))

    def tint(self, actor, color, rough=0.85, slot=0):
        """用 M_OW_Tint 生成材质实例，给角色/地面稳定上色（不依赖原材质颜色）。"""
        if not self._tint_mat:
            return False
        try:
            dyn = unreal.KismetMaterialLibrary.create_dynamic_material_instance(
                self.world, self._tint_mat)
            dyn.set_vector_parameter_value("Color", color)
            dyn.set_scalar_parameter_value("Rough", rough)
            comp = None
            try:
                comp = actor.get_component_by_class(unreal.SkeletalMeshComponent)
            except Exception:
                comp = None
            if not comp:
                try:
                    comp = actor.static_mesh_component
                except Exception:
                    comp = None
            if not comp:
                return False
            comp.set_material(slot, dyn)
            return True
        except Exception as e:
            if not getattr(self, "_tint_err", False):
                self._tint_err = True
                log("染色失败: %r" % (e,))
            return False

    def remap_ground(self, world):
        """把过黑的沥青换成中等灰度，避免街道糊成一片死黑。"""
        try:
            actors = list(unreal.GameplayStatics.get_all_actors_of_class(
                world, unreal.StaticMeshActor))
        except Exception as e:
            log("地面重映射取演员失败: %r" % (e,))
            return
        swap = {
            "WorldGridMaterial": "/Game/OpenWorld/Materials/M_OW_T_Asphalt.M_OW_T_Asphalt",
            "M_OW_AsphaltDark": "/Game/OpenWorld/Materials/M_OW_Asphalt.M_OW_Asphalt",
            "M_OW_AsphaltFlat2": "/Game/OpenWorld/Materials/M_OW_AsphaltNeutral.M_OW_AsphaltNeutral",
            "M_OW_AsphaltFlat": "/Game/OpenWorld/Materials/M_OW_AsphaltNeutral.M_OW_AsphaltNeutral",
        }
        cache = {}
        n = 0
        for a in actors:
            try:
                comp = a.static_mesh_component
                cur = comp.get_material(0)
                if not cur:
                    continue
                key = cur.get_path_name().split(".")[-1]
                if key == "WorldGridMaterial":
                    if "WorldGridMaterial" not in cache:
                        cache["WorldGridMaterial"] = unreal.load_asset(swap["WorldGridMaterial"])
                    if cache["WorldGridMaterial"]:
                        comp.set_material(0, cache["WorldGridMaterial"])
                        n += 1
                    continue
                if key not in swap:
                    continue
                if key not in cache:
                    cache[key] = unreal.load_asset(swap[key])
                if cache[key]:
                    comp.set_material(0, cache[key])
                    n += 1
            except Exception:
                continue
        log("地面处理 %d 个" % n)

    def setup_look(self, world):
        """运行时调光调色与镜头：把发灰的画面拉出对比，并把第三人称镜头拉开。"""
        # 第三人称弹簧臂
        try:
            arm = self.pawn.get_component_by_class(unreal.SpringArmComponent)
            if arm:
                arm.set_editor_property("target_arm_length", 260.0)
                arm.set_editor_property("socket_offset", unreal.Vector(0.0, 46.0, 34.0))
                arm.set_editor_property("camera_lag_speed", 14.0)
                log("镜头：弹簧臂 -> %s" % (arm.get_editor_property("target_arm_length"),))
            cam_loc = self.cam.get_camera_location() if self.cam else None
            pawn_loc = self.pawn.get_actor_location()
            if cam_loc:
                log("镜头位置 cam=(%.0f,%.0f,%.0f) pawn=(%.0f,%.0f,%.0f) 距=%.0f" % (
                    cam_loc.x, cam_loc.y, cam_loc.z, pawn_loc.x, pawn_loc.y, pawn_loc.z,
                    vlen(cam_loc - pawn_loc)))
        except Exception as e:
            log("弹簧臂调整失败: %r" % (e,))

        gs = unreal.GameplayStatics
        self.remap_ground(world)
        # 平行光：把太阳抬高，避免高楼把整条街都压在阴影里
        try:
            for a in gs.get_all_actors_of_class(world, unreal.DirectionalLight):
                lc = a.get_component_by_class(unreal.DirectionalLightComponent)
                if lc:
                    lc.set_intensity(10.0)
                    lc.set_light_color(unreal.LinearColor(1.0, 0.95, 0.88, 1.0))
                    try:
                        a.set_actor_rotation(unreal.Rotator(0.0, -46.0, 38.0), False)
                    except Exception:
                        pass
                    log("平行光 -> 4 lux / 46° 高角")
        except Exception as e:
            log("平行光调整失败: %r" % (e,))

        # 天光
        try:
            for a in gs.get_all_actors_of_class(world, unreal.SkyLight):
                lc = a.get_component_by_class(unreal.SkyLightComponent)
                if lc:
                    lc.set_intensity(2.4)
                    try:
                        lc.set_editor_property("real_time_capture", True)
                        lc.recapture_sky()
                    except Exception:
                        pass
                    log("天光 -> 2.0 实时捕获")
        except Exception as e:
            log("天光调整失败: %r" % (e,))

        # 大气雾
        try:
            for a in gs.get_all_actors_of_class(world, unreal.ExponentialHeightFog):
                fc = a.get_component_by_class(unreal.ExponentialHeightFogComponent)
                if fc:
                    fc.set_editor_property("fog_density", 0.0035)
                    fc.set_editor_property("fog_height_falloff", 0.15)
                    fc.set_editor_property("start_distance", 2000.0)
                    fc.set_editor_property("fog_inscattering_luminance",
                                           unreal.LinearColor(0.34, 0.38, 0.45, 1.0))
                    log("雾：密度 0.0035")
        except Exception as e:
            log("雾调整失败: %r" % (e,))

        # 后处理：对比 / 饱和 / 暗角 / 固定曝光
        try:
            for a in gs.get_all_actors_of_class(world, unreal.PostProcessVolume):
                s = a.settings
                for key, val in (
                    ("override_auto_exposure_min_brightness", True),
                    ("auto_exposure_min_brightness", 1.3),
                    ("override_auto_exposure_max_brightness", True),
                    ("auto_exposure_max_brightness", 1.3),
                    ("override_color_saturation", True),
                    ("color_saturation", unreal.Vector4(1.10, 1.10, 1.12, 1.0)),
                    ("override_color_contrast", True),
                    ("color_contrast", unreal.Vector4(1.05, 1.05, 1.06, 1.0)),
                    ("override_vignette_intensity", True),
                    ("vignette_intensity", 0.35),
                    ("override_bloom_intensity", True),
                    ("bloom_intensity", 0.45),
                    ("override_motion_blur_amount", True),
                    ("motion_blur_amount", 0.1),
                    ("override_film_slope", True),
                    ("film_slope", 0.92),
                    ("override_film_toe", True),
                    ("film_toe", 0.42),
                ):
                    try:
                        s.set_editor_property(key, val)
                    except Exception:
                        pass
                a.settings = s
                log("后处理已调整")
        except Exception as e:
            log("后处理调整失败: %r" % (e,))

    def zone_at(self, loc):
        best = None
        bd = 1e18
        for code, x, y in ZONES:
            d = (loc.x - x) ** 2 + (loc.y - y) ** 2
            if d < bd:
                bd = d
                best = code
        return best, math.sqrt(bd) / 100.0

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
        self._zmap = {}
        self._tint_mat = None
        try:
            self._tint_mat = unreal.load_asset("/Game/OpenWorld/Materials/M_OW_Tint.M_OW_Tint")
        except Exception:
            self._tint_mat = None

        for i, a in enumerate(self.find_by_tag(TAG_ZOMBIE)):
            z = {
                "actor": a, "hp": ZOMBIE_HP, "alive": True, "state": "idle",
                "st_t": 0.0, "cd": random.uniform(0.0, 0.8), "dying": 0.0,
                "anim": "", "speed": ZOMBIE_SPEED * random.uniform(0.84, 1.14),
                "rate": random.uniform(0.88, 1.12), "avoid_t": 0.0,
                "avoid_side": 1.0 if i % 2 == 0 else -1.0, "probe_t": random.uniform(0, 0.7),
                "yaw": 0.0, "stagger": 0.0,
            }
            self.zombies.append(z)
            self._zmap[a] = z
            cols = ("zombie_a", "zombie_b", "zombie_c")
            self.apply_mat(a, MATS[cols[i % 3]])

        self.tracers = self.find_by_tag(TAG_TRACER)
        self.muzzles = self.find_by_tag(TAG_MUZZLE)
        guns = self.find_by_tag(TAG_GUN)
        self.gun = guns[0] if guns else None
        self.crates = self.find_by_tag(TAG_CRATE)
        if not self.crates:
            try:
                self.crates = [a for a in unreal.GameplayStatics.get_all_actors_of_class(
                    self.world, unreal.StaticMeshActor)
                    if "crate" in (a.get_actor_label() or "").lower()]
            except Exception:
                self.crates = []
        self._looted = set()

        for a in self.tracers + self.muzzles:
            try:
                a.set_actor_hidden_in_game(True)
            except Exception:
                pass

        self.apply_mat(self.pawn, MATS["player"])
        self.setup_look(world)

        self.attach_gun()
        self.weapons = WeaponState()
        self.hp = 100.0
        self.dead = False
        self.kills = 0
        self.shots = 0
        self.hits = 0
        self.heads = 0
        self.looted = 0
        self.zone_name = ""
        self.crate_dist = -1.0
        self.kb.clear()
        try:
            self._base_fov = self.cam.get_fov()
        except Exception:
            self._base_fov = 90.0
        self._base_speed = 500.0
        try:
            cm = self.pawn.character_movement
            if cm and cm.max_walk_speed > 1.0:
                self._base_speed = cm.max_walk_speed
        except Exception:
            pass
        self._st_t = 0.0
        try:
            self._self_test = "owtest" in (unreal.SystemLibrary.get_command_line() or "")
        except Exception:
            self._self_test = False
        self._ready = True
        try:
            unreal.SystemLibrary.print_string(
                self.world,
                "WASD 移动 · SHIFT 冲刺 · 右键机瞄 · 左键开火 · R 换弹 · 1/2/3 或 Q 换枪 · E 拾取补给",
                True, False, unreal.LinearColor(1.0, 0.92, 0.55, 1.0), 12.0, "ow_hint")
        except Exception:
            pass
        log("会话开始 敌人=%d 补给=%d 区域=%d 曳光弹=%d 出生点=(%.0f,%.0f,%.0f)" % (
            len(self.zombies), len(self.crates), len(self.zones), len(self.tracers),
            self.spawn_point.x, self.spawn_point.y, self.spawn_point.z))
        return True

    def apply_gun_look(self):
        """按当前武器调整枪模型尺寸，让换枪在画面上能被看见。"""
        if not self.gun or not self.gun_attached:
            return
        cfg = self.weapons.cfg
        try:
            s = cfg["scale"]
            self.gun.set_actor_scale3d(unreal.Vector(s[0], s[1], s[2]))
            self.gun.set_actor_relative_location(unreal.Vector(0.0, 0.0, -4.0), False, False)
            self.gun.set_actor_relative_rotation(unreal.Rotator(0.0, 0.0, 0.0), False, False)
        except Exception as e:
            log("枪模型调整失败: %r" % (e,))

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
            self.gun_attached = True
            self.apply_gun_look()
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
        self._zmap = {}
        self.tracers = []
        self.muzzles = []
        self.crates = []
        self.zones = []
        self.gun = None
        self.gun_attached = False

    # ---------- 战斗 ----------
    def muzzle_pos(self):
        try:
            return self.pawn.get_actor_location() + unreal.Vector(0, 0, 62)
        except Exception:
            return self.pawn.get_actor_location()

    def trace(self, start, end):
        """真实射线，返回 (撞墙距离, 命中Actor, 命中点, 骨骼名)。打空返回全 0。"""
        ignore = [a for a in (getattr(self, "pawn", None), getattr(self, "gun", None)) if a]
        try:
            hr = unreal.SystemLibrary.line_trace_single(
                self.world, start, end, unreal.TraceTypeQuery.TRACE_TYPE_QUERY1,
                False, ignore, unreal.DrawDebugTrace.NONE, True)
            if not hr:
                return (0.0, None, None, "")
            d = hr.to_dict()
            return (float(d.get("distance") or 0.0), d.get("hit_actor"),
                    d.get("location"), str(d.get("bone_name") or ""))
        except Exception as e:
            if not getattr(self, "_trace_err", False):
                self._trace_err = True
                log("射线失败: %r" % (e,))
            return (0.0, None, None, "")

    def pick_target(self, cam_loc, aim, max_dist):
        """在瞄准锥里挑最近的敌人（还需通过墙体校验）。"""
        best = None
        best_d = 1e9
        for z in self.zombies:
            if not z["alive"]:
                continue
            a = z["actor"]
            zp = a.get_actor_location() + unreal.Vector(0, 0, 92.0)
            d = zp - cam_loc
            dist = vlen(d)
            if dist < 40.0 or dist > max_dist:
                continue
            n = vnorm(d)
            dot = n.x * aim.x + n.y * aim.y + n.z * aim.z
            if dot <= 0.0:
                continue
            ang = math.acos(max(-1.0, min(1.0, dot)))
            if ang > math.radians(2.6):
                continue
            if dist < best_d:
                best_d = dist
                best = z
        return (best, best_d) if best else (None, 0.0)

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

        hit_any = False
        head_any = False
        impact = None
        spread_mul = 0.45 if self._ads else 1.0

        for p in range(cfg["pellets"]):
            sp = math.radians(cfg["spread"] * spread_mul)
            dx = math.tan(sp) * (0.75 if cfg["pellets"] > 1 else 1.0)
            aim = vnorm(fwd + right * random.uniform(-dx, dx) + up * random.uniform(-dx, dx))
            far = cam_loc + aim * cfg["range"]
            wall_d, wall_actor, wall_pt, bone = self.trace(cam_loc, far)

            z, zdist = self.pick_target(cam_loc, aim, cfg["range"])
            blocked = wall_d > 1.0 and zdist > 0.0 and wall_d < zdist - 35.0
            # 射线直接打到敌人（网格体有碰撞）也算命中
            zdir = self._zmap.get(wall_actor) if wall_actor is not None else None
            if zdir is not None and zdir["alive"] and not blocked:
                z, zdist = zdir, wall_d

            if z is not None and not blocked:
                head = "head" in (bone or "").lower()
                dmg = cfg["dmg"] * (2.1 if head else 1.0)
                z["hp"] -= dmg
                hit_any = True
                if head:
                    head_any = True
                z["stagger"] = ZOMBIE_HIT_REACT
                if z["state"] not in ("attack", "hit"):
                    self.set_anim(z, "hit", False)
                    z["state"] = "hit"
                    z["st_t"] = 0.0
                if z["hp"] <= 0:
                    self.kill_zombie(z)
                if impact is None:
                    impact = wall_pt if (zdir is not None and wall_d > 1.0) else (
                        z["actor"].get_actor_location() + unreal.Vector(0, 0, 92.0))
            elif impact is None:
                impact = wall_pt if wall_d > 1.0 else far

        if impact:
            self.show_tracer(self.muzzle_pos(), impact)
        self.flash_muzzle()
        if hit_any:
            self.hits += 1
            self._hitmarker_until = time.time() + 0.12
        if head_any:
            self.heads += 1

        # 后坐力
        try:
            self.pc.add_pitch_input(-cfg["kick"] * random.uniform(0.8, 1.2))
            self.pc.add_yaw_input(random.uniform(-0.25, 0.25) * cfg["kick"])
        except Exception:
            pass

    def kill_zombie(self, z):
        z["alive"] = False
        z["dying"] = 2.2
        z["state"] = "dead"
        self.kills += 1
        self.set_anim(z, "death" if random.random() < 0.5 else "death2", False)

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

    def switch_to(self, idx):
        w = self.weapons
        idx = max(0, min(len(WEAPONS) - 1, idx))
        if idx == w.index:
            return
        w.index = idx
        w.reloading = 0.0
        w.reload_slot = -1
        w.cooldown = max(w.cooldown, 0.35)
        self._switch_flash = time.time() + 0.9
        self.apply_gun_look()
        log("换枪 -> %s" % WEAPONS[idx]["name"])
        try:
            unreal.SystemLibrary.print_string(
                self.world, "▸ " + WEAPONS[idx]["name"], True, False,
                unreal.LinearColor(1.0, 0.85, 0.3, 1.0), 1.0, "ow_swap")
        except Exception:
            pass

    def set_anim(self, z, name, loop=True, rate=1.0):
        if z["anim"] == name:
            return
        try:
            comp = z["actor"].skeletal_mesh_component
            if not comp:
                return
            comp.play_animation(self.anim(name), loop)
            comp.set_play_rate(rate)
            if loop:
                comp.set_position(random.uniform(0.0, 1.1), False)
            z["anim"] = name
        except Exception as e:
            log("动画切换失败 %s: %r" % (name, e))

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
            a.set_actor_scale3d(unreal.Vector(0.018, 0.018, max(0.3, dist / 100.0)))
            a.set_actor_hidden_in_game(False)
            self._tracer_live.append({"actor": a, "until": time.time() + 0.035})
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
                if self._active_muzzle:
                    self._active_muzzle.set_actor_hidden_in_game(True)
            except Exception:
                pass
            self.muzzle_until = 0.0

    def flash_muzzle(self):
        if not self.muzzles:
            return
        a = self.muzzles[self.tracer_idx % len(self.muzzles)]
        try:
            a.set_actor_location(self.muzzle_pos(), False, False)
            a.set_actor_hidden_in_game(False)
            self.muzzle_until = time.time() + 0.04
            self._active_muzzle = a
        except Exception:
            pass

    # ---------- 敌人 ----------
    def update_zombies(self, dt, player_loc):
        # 同屏最多 3 只同时进攻，避免被围死后毫无操作空间
        attackers = sum(1 for z in self.zombies if z["alive"] and z["state"] == "attack")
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
            z["cd"] = max(0.0, z["cd"] - dt)

            # 受击硬直
            if z["stagger"] > 0:
                z["stagger"] -= dt
                if z["stagger"] <= 0 and z["state"] == "hit":
                    z["anim"] = ""
                    z["state"] = "idle"
                continue

            if dist > ZOMBIE_AGGRO:
                if z["state"] != "idle":
                    z["state"] = "idle"
                    self.set_anim(z, "idle", True, z["rate"] * 0.9)
                continue

            # 面向玩家：平滑转头
            target_yaw = yaw_of(delta)
            cur = z["yaw"] or 0.0
            diff = ((target_yaw - cur + 180.0) % 360.0) - 180.0
            z["yaw"] = cur + diff * min(1.0, 7.0 * dt)

            if z["state"] == "attack":
                z["st_t"] += dt
                if z["st_t"] >= ZOMBIE_ATTACK_WINDUP and not z.get("did_hit"):
                    z["did_hit"] = True
                    if dist <= ZOMBIE_ATTACK_RANGE + 55.0:
                        self.hp -= ZOMBIE_ATTACK_DMG
                        self._since_hurt = 0.0
                        if self.hp <= 0:
                            self.player_die()
                if z["st_t"] >= 1.05:
                    z["state"] = "idle"
                    z["did_hit"] = False
                    z["anim"] = ""
                continue

            if dist <= ZOMBIE_ATTACK_RANGE:
                if z["cd"] <= 0 and attackers < 3:
                    z["cd"] = ZOMBIE_ATTACK_CD
                    z["state"] = "attack"
                    attackers += 1
                    z["st_t"] = 0.0
                    z["did_hit"] = False
                    z["anim"] = ""
                    self.set_anim(z, "attack" if random.random() < 0.7 else "attack2",
                                  False, random.uniform(0.95, 1.12))
                else:
                    if z["anim"] != "idle":
                        z["anim"] = ""
                        self.set_anim(z, "idle", True, z["rate"])
                try:
                    a.set_actor_rotation(unreal.Rotator(0.0, 0.0, z["yaw"]), False)
                except Exception:
                    pass
                continue

            # 追击：直线 + 绕障 + 互相分离
            flat = unreal.Vector(delta.x, delta.y, 0.0)
            n = vnorm(flat)
            z["probe_t"] -= dt
            if z["probe_t"] <= 0.0:
                z["probe_t"] = 0.55
                probe_end = loc + unreal.Vector(0, 0, 70.0) + n * 240.0
                wd, wa, _, _ = self.trace(loc + unreal.Vector(0, 0, 70.0), probe_end)
                if wd > 1.0 and self._zmap.get(wa) is None:
                    z["avoid_t"] = 0.55
                    z["avoid_side"] = -z["avoid_side"]
            if z["avoid_t"] > 0:
                z["avoid_t"] -= dt
                n = vrot(n, 58.0 * z["avoid_side"])

            step = z["speed"] * dt
            new_loc = loc + n * step
            try:
                # 分离：避免叠成一坨
                for z2 in self.zombies:
                    if z2 is z or not z2["alive"]:
                        continue
                    p2 = z2["actor"].get_actor_location()
                    dd = new_loc - p2
                    dd.z = 0.0
                    dl = vlen(dd)
                    if 1.0 < dl < 95.0:
                        new_loc = new_loc + vnorm(dd) * (95.0 - dl) * 0.45
                a.set_actor_location(new_loc, False, False)
                a.set_actor_rotation(unreal.Rotator(0.0, 0.0, z["yaw"]), False)
            except Exception:
                pass

            if z["anim"] != "run":
                z["anim"] = ""
                self.set_anim(z, "run", True, z["rate"])

    def player_die(self):
        if self.dead:
            return
        self.dead = True
        self.hp = 0.0
        log("玩家阵亡 击杀=%d" % self.kills)
        try:
            comp = self.pawn.get_component_by_class(unreal.SkeletalMeshComponent)
            comp.play_animation(self.anim("death"), False)
        except Exception:
            pass

    def respawn(self):
        self.hp = 100.0
        self.dead = False
        self._since_hurt = 99.0
        try:
            self.pawn.set_actor_location(self.spawn_point, False, False)
            self.pawn.set_actor_rotation(unreal.Rotator(0.0, -90.0, 0.0), False)
            comp = self.pawn.get_component_by_class(unreal.SkeletalMeshComponent)
            comp.play_animation(self.anim("idle"), True)
        except Exception:
            pass
        log("玩家重生")

    # ---------- 探索 ----------
    def scan_around(self, player_loc):
        best = -1.0
        for c in self.crates:
            if c in self._looted:
                continue
            try:
                d = vlen(c.get_actor_location() - player_loc)
                if best < 0 or d < best:
                    best = d
            except Exception:
                continue
        self.crate_dist = best
        code, zd = self.zone_at(player_loc)
        self.zone_name = "%s · %.0fm" % (code, zd) if zd < 400.0 else "荒野"

    def try_loot(self, player_loc):
        near = None
        nd = 1e9
        for c in self.crates:
            if c in self._looted:
                continue
            try:
                d = vlen(c.get_actor_location() - player_loc)
                if d < nd:
                    nd = d
                    near = c
            except Exception:
                continue
        if not near or nd > 380.0:
            return
        try:
            near.set_actor_hidden_in_game(True)
        except Exception:
            pass
        self._looted.add(near)
        self.looted += 1
        w = self.weapons
        msg = ""
        if self.looted % 3 == 0:
            self.hp = min(100.0, self.hp + 30.0)
            msg = "医疗包 +30 HP"
        else:
            amt = 30
            self.weapons.reserve = [min(WEAPONS[i]["reserve_max"], self.weapons.reserve[i] + amt)
                                    for i in range(len(WEAPONS))]
            msg = "弹药 +%d ×3" % amt
        try:
            unreal.SystemLibrary.print_string(
                self.world, "拾取：" + msg, True, False,
                unreal.LinearColor(0.5, 1.0, 0.6, 1.0), 1.4, "ow_loot")
        except Exception:
            pass
        log("拾取补给(%d) %s 剩余=%d" % (self.looted, msg, len(self.crates) - self.looted))

    # ---------- 主循环 ----------
    def hud(self):
        w = self.weapons
        cfg = w.cfg
        if self.dead:
            txt = "☠ 已阵亡 — 按 R 重生   击杀 %d" % self.kills
        elif w.reloading > 0:
            txt = "HP %d   %s  换弹中…  %d / %d" % (self.hp, cfg["name"], w.ammo[w.index], w.reserve[w.index])
        else:
            txt = "HP %d   %s   %d / %d   ·  击杀 %d  存活 %d" % (
                self.hp, cfg["name"], w.ammo[w.index], w.reserve[w.index],
                self.kills, sum(1 for z in self.zombies if z["alive"]))
        try:
            unreal.SystemLibrary.print_string(self.world, txt, True, False,
                                              unreal.LinearColor(0.85, 1.0, 0.75, 1.0), 0.2, "ow_hud")
            if self.crate_dist > 0 and self.crate_dist < 15000.0:
                ctext = "最近补给 %.0fm" % (self.crate_dist / 100.0)
            else:
                ctext = "附近无补给"
            sub = "区域 %s   %s   已拾取 %d" % (self.zone_name or "—", ctext, self.looted)
            unreal.SystemLibrary.print_string(self.world, sub, True, False,
                                              unreal.LinearColor(0.62, 0.82, 1.0, 1.0), 0.2, "ow_hud2")
            cross = "✜" if self._ads else "+"
            unreal.SystemLibrary.print_string(self.world, cross, True, False,
                                              unreal.LinearColor(1.0, 1.0, 1.0, 0.9), 0.2, "ow_cross")
            if time.time() < self._hitmarker_until:
                unreal.SystemLibrary.print_string(self.world, "×", True, False,
                                                  unreal.LinearColor(1.0, 0.35, 0.3, 1.0), 0.12, "ow_hitmark")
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

        now = time.time()
        self.update_fx(now)

        w = self.weapons
        w.cooldown = max(0.0, w.cooldown - dt)
        if w.reloading > 0:
            w.reloading -= dt
            if w.reloading <= 0:
                self.finish_reload()

        kb = self.kb
        # 换枪：1/2/3、小键盘、Q 循环
        if kb.pressed("1") or kb.pressed("N1"):
            self.switch_to(0)
        elif kb.pressed("2") or kb.pressed("N2"):
            self.switch_to(1)
        elif kb.pressed("3") or kb.pressed("N3"):
            self.switch_to(2)
        elif kb.pressed("Q"):
            self.switch_to((w.index + 1) % len(WEAPONS))

        if kb.pressed("R"):
            if self.dead:
                self.respawn()
            else:
                self.start_reload()

        # 机瞄（右键收束准星与视野）
        self._ads = self.ue_down("RightMouseButton")
        try:
            self.cam.set_fov(self._base_fov * (0.72 if self._ads else 1.0))
        except Exception:
            pass

        # 冲刺
        try:
            cm = self.pawn.character_movement
            if cm:
                sprint = kb.down("SHIFT") and not self._ads and not self.dead
                cm.max_walk_speed = self._base_speed * (1.55 if sprint else 1.0)
        except Exception:
            pass

        self._since_hurt += dt
        if not self.dead and self._since_hurt > 7.0 and self.hp < 100.0:
            self.hp = min(100.0, self.hp + 5.5 * dt)

        if self.dead:
            self.hud()
            return

        if self.ue_down("LeftMouseButton"):
            cfg = w.cfg
            if cfg["auto"] or w.cooldown <= 0:
                self.fire()

        self._scan_t += dt
        if self._scan_t > 0.35:
            self._scan_t = 0.0
            self.scan_around(self.pawn.get_actor_location())

        if kb.pressed("E"):
            self.try_loot(self.pawn.get_actor_location())

        # 无窗口自测：自动瞄准最近的敌人并开火
        if self._self_test:
            self._st_t += dt
            near = None
            near_d = 1e9
            cam_loc = self.cam.get_camera_location()
            for z in self.zombies:
                if not z["alive"]:
                    continue
                zp = z["actor"].get_actor_location() + unreal.Vector(0, 0, 92.0)
                d = vlen(zp - cam_loc)
                if d < near_d:
                    near_d = d
                    near = zp
            if near is not None:
                try:
                    self.pc.set_control_rotation(MATH.find_look_at_rotation(cam_loc, near))
                except Exception:
                    pass
            if self._st_t >= 0.22:
                self._st_t = 0.0
                self.fire()

        self.update_zombies(dt, self.pawn.get_actor_location())
        self.hud()

        self._log_t += dt
        if self._log_t > 5.0:
            self._log_t = 0.0
            log("状态 hp=%.0f %s 弹药=%d/%d 射击=%d 命中=%d 爆头=%d 击杀=%d 存活=%d 区域=%s 补给=%.0fm" % (
                self.hp, w.cfg["name"], w.ammo[w.index], w.reserve[w.index],
                self.shots, self.hits, self.heads, self.kills,
                sum(1 for z in self.zombies if z["alive"]), self.zone_name, self.crate_dist))


_game = Game()
_handle = [None]


def _on_tick(dt):
    try:
        _game.tick(dt)
    except Exception as e:
        import traceback
        log("tick 异常: %r\n%s" % (e, traceback.format_exc()))
    return True


def start():
    if _handle[0] is None:
        _handle[0] = unreal.register_ticker_callback(_on_tick)
        log("OW 运行时已启动 v0.2 键盘=%s" % ("Win32" if _game.kb.ok else "UE轮询"))


def stop():
    if _handle[0] is not None:
        unreal.unregister_ticker_callback(_handle[0])
        _handle[0] = None


start()
















