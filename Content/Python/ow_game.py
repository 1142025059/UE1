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
TAG_ZOMBIE_PART = "ow_zombie_part"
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

# Quaternius 末日套件的僵尸（ow_zombie_setup.py 换的模型）。
# prefix/base 用来拼动画路径：<base>/SkeletalMeshes/PP_<prefix>_<动作>
# 模型正面朝 +Y，所以朝向要补 yaw_off。
ZOMBIE_TYPES = {
    "Chubby": {
        "prefix": "ZombieChubby",
        "base": "/Game/Characters/Poly/ZombieChubby/SM_PP_VlXjG0N8Eg_Zombie",
        "anim": {"idle": "Idle", "run": "Run", "attack": "Punch", "attack2": "Run_Attack",
                 "hit": "HitReact", "death": "Death", "death2": "Death"},
        "hp": 110.0, "speed": 1.0, "yaw_off": -90.0,
    },
    "Zombie2": {
        "prefix": "Zombie2",
        "base": "/Game/Characters/Poly/Zombie2/SM_PP_22K0aSZkHV_Zombie",
        "anim": {"idle": "Idle", "run": "Run_Arms", "attack": "Punch", "attack2": "Run_Attack",
                 "hit": "HitReact", "death": "Death", "death2": "Death"},
        "hp": 90.0, "speed": 1.14, "yaw_off": -90.0,
    },
    "BigArm": {
        "prefix": "BigArm",
        "base": "/Game/Characters/Poly/BigArm/SM_PP_KaVJET0WHx_Big_arm",
        "anim": {"idle": "Idle", "run": "Run", "attack": "Punch", "attack2": "Run_Attack",
                 "hit": "HitReact", "death": "Death", "death2": "Death"},
        "hp": 260.0, "speed": 0.78, "yaw_off": -90.0,
    },
    "Half": {
        "prefix": "ZombieHalf",
        "base": "/Game/Characters/Poly/ZombieHalf/SM_PP_Htcsn9OrXJ_Zombie_half",
        "anim": {"idle": "Idle", "run": "Crawl", "attack": "Run", "attack2": "Crawl",
                 "hit": "HitReact", "death": "Death", "death2": "Death"},
        "hp": 55.0, "speed": 0.52, "yaw_off": -90.0,
    },
}

# 玩家角色：Quaternius 幸存者 Sam（战术头盔 + 护目镜），运行时换到蓝图角色身上。
# 同样正面朝 +Y，所以网格的相对偏航要设成 -90；手部没有 Hand 骨，握把位置用 Middle1.R。
# Sam 没有开火/换弹动画：开火时保持当前持枪姿势（靠枪口焰 + 后坐反馈），换弹用 Duck（下蹲）。
PLAYER_MODEL = {
    "base": "/Game/Characters/Poly/Sam/SM_PP_UcLErL2W37_Characters_Sam",
    "mesh": "Sam",
    "prefix": "Sam",
    "mat": "/Game/OpenWorld/Materials/M_OW_Player_Sam",
    "anim": {"p_idle": "Idle_Gun", "r_idle": "Idle_Gun",
             "p_jog": "Run_Gun", "r_jog": "Run_Gun",
             "p_fire": None, "r_fire": None,
             "p_reload": "Duck", "r_reload": "Duck",
             "death": "Death"},
    "yaw": -90.0, "scale": 1.16, "x_off": 14.0,
    "grip": "Middle1_R",
}
# 枪模型整体放大一点：第三人称镜头 2 米外，原尺寸在屏幕上太小
GUN_SCALE = 1.0
# 越肩镜头（相对角色枢轴，单位 cm）。幸存者模型头大身小，镜头要退远一点才看得全
CAM_BACK = 300.0
CAM_SIDE = 125.0
CAM_UP = 45.0
CAM_PIVOT_Z = 55.0
# 相机被墙顶到比这更近时，临时隐藏角色和枪
CAM_HIDE_DIST = 105.0
ZOMBIE_AGGRO = 2900.0
ZOMBIE_ATTACK_RANGE = 190.0
ZOMBIE_ATTACK_CD = 1.75
ZOMBIE_ATTACK_WINDUP = 0.42
ZOMBIE_ATTACK_DMG = 4.5
ZOMBIE_HIT_REACT = 0.34
# 命中点离头部中心小于这个距离（cm）算爆头。Q 版僵尸头很大，给宽一点
HEAD_RADIUS = 36.0

ANIM = {
    "idle": "/Game/Characters/Mannequins/Anims/Unarmed/MM_Idle.MM_Idle",
    "run": "/Game/Characters/Mannequins/Anims/Unarmed/Jog/MF_Unarmed_Jog_Fwd.MF_Unarmed_Jog_Fwd",
    "walk": "/Game/Characters/Mannequins/Anims/Unarmed/MM_Walk_Fwd.MM_Walk_Fwd",
    "attack": "/Game/Characters/Mannequins/Anims/Unarmed/Attack/MM_Attack_01.MM_Attack_01",
    "attack2": "/Game/Characters/Mannequins/Anims/Unarmed/Attack/MM_Attack_02.MM_Attack_02",
    "hit": "/Game/Characters/Mannequins/Anims/Unarmed/Rifle/MM_HitReact_Front_01.MM_HitReact_Front_01",
    "death": "/Game/Characters/Mannequins/Anims/Death/MM_Death_Front_01.MM_Death_Front_01",
    "death2": "/Game/Characters/Mannequins/Anims/Death/MM_Death_Back_01.MM_Death_Back_01",
    # 玩家持枪动画：手枪一套、步枪一套（霰弹枪用步枪套）
    "p_idle": "/Game/Characters/Mannequins/Anims/Pistol/MF_Pistol_Idle_ADS.MF_Pistol_Idle_ADS",
    "p_jog": "/Game/Characters/Mannequins/Anims/Pistol/Jog/MF_Pistol_Jog_Fwd.MF_Pistol_Jog_Fwd",
    "p_fire": "/Game/Characters/Mannequins/Anims/Pistol/MM_Pistol_Fire.MM_Pistol_Fire",
    "p_reload": "/Game/Characters/Mannequins/Anims/Pistol/MM_Pistol_Reload.MM_Pistol_Reload",
    "p_walk": "/Game/Characters/Mannequins/Anims/Pistol/Walk/MF_Pistol_Walk_Fwd.MF_Pistol_Walk_Fwd",
    "r_idle": "/Game/Characters/Mannequins/Anims/Rifle/MF_Rifle_Idle_ADS.MF_Rifle_Idle_ADS",
    "r_jog": "/Game/Characters/Mannequins/Anims/Rifle/Jog/MF_Rifle_Jog_Fwd.MF_Rifle_Jog_Fwd",
    "r_fire": "/Game/Characters/Mannequins/Anims/Rifle/MM_Rifle_Fire.MM_Rifle_Fire",
    "r_reload": "/Game/Characters/Mannequins/Anims/Rifle/MM_Rifle_Reload.MM_Rifle_Reload",
    "r_walk": "/Game/Characters/Mannequins/Anims/Rifle/Walk/MF_Rifle_Walk_Fwd.MF_Rifle_Walk_Fwd",
}

try:
    import ow_gundef
except Exception:
    try:
        import sys
        sys.path.insert(0, r"D:\_workspace\ue_pro\ue_01\我的项目\Content\Python")
        import ow_gundef
    except Exception as _e:
        ow_gundef = None
        print("[ow_game] ow_gundef 导入失败: %r" % (_e,))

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
    # 鼠标键也走 Win32：PlayerController.is_input_key_down 在本工程读不到键
    "LMB": 0x01, "RMB": 0x02, "MMB": 0x04,
}


class Keyboard(object):
    """Win32 直读键鼠状态。

    GetAsyncKeyState 是全局读取，所以必须加一道"前台窗口是不是本进程"的守卫，
    否则玩家在别的窗口里打字也会开火。guard=False 可在自测里关掉守卫。
    """

    def __init__(self):
        self.ok = False
        self.guard = True
        self._prev = {}
        self._user32 = None
        self._ctypes = None
        self._pid = 0
        self._focus_ok = True
        self._focus_t = 0.0
        try:
            import ctypes
            import os
            from ctypes import wintypes
            self._ctypes = ctypes
            self._os = os
            u = ctypes.windll.user32
            u.GetForegroundWindow.restype = wintypes.HWND
            u.GetAsyncKeyState.argtypes = [ctypes.c_int]
            u.GetAsyncKeyState.restype = ctypes.c_short
            self._user32 = u
            self._pid = os.getpid()
            self.ok = True
        except Exception:
            self.ok = False

    def _refresh_focus(self):
        now = time.time()
        if now - self._focus_t < 0.25:
            return
        self._focus_t = now
        try:
            h = self._user32.GetForegroundWindow()
            if not h:
                self._focus_ok = False
                return
            pid = self._ctypes.c_ulong(0)
            self._user32.GetWindowThreadProcessId(h, self._ctypes.byref(pid))
            self._focus_ok = (pid.value == self._pid)
        except Exception:
            self._focus_ok = True

    def focused(self):
        if not self.ok or not self.guard:
            return True
        self._refresh_focus()
        return self._focus_ok

    def _raw(self, name):
        if not self.ok:
            return None
        vk = VK.get(name)
        if vk is None:
            return None
        try:
            return int(self._user32.GetAsyncKeyState(vk)) & 0xFFFF
        except Exception:
            return None

    def down(self, name):
        if not self.ok:
            return False
        if not self.focused():
            return False
        st = self._raw(name)
        if st is None:
            return False
        return bool(st & 0x8000)

    def pressed(self, name):
        """边沿触发：按下瞬间只返回一次 True。

        用 GetAsyncKeyState 的最低位（"上次读取后是否按下过"），
        这样哪怕玩家手速再快、帧率再低，一次轻点也不会被漏掉。
        """
        if not self.ok or not self.focused():
            return False
        st = self._raw(name)
        if st is None:
            return False
        is_down = bool(st & 0x8000)
        was = self._prev.get(name, False)
        self._prev[name] = is_down
        return bool(st & 0x0001) or (is_down and not was)

    def clear(self):
        self._prev = {}

    def drain(self):
        """把每个键读一遍，清掉进程启动前残留的"刚按下"标记，避免开局凭空换枪。"""
        if not self.ok:
            return
        for name in VK:
            try:
                self._user32.GetAsyncKeyState(VK[name])
            except Exception:
                pass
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
        self.cam_actor = None
        self._cam_loc = None
        self._cam_rot = None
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
        self._st_hold = 0.0
        self._st_target = None
        self._log_t = 0.0
        self._scan_t = 0.0
        self._since_hurt = 99.0
        self._ads = False
        self._base_fov = 90.0
        self._hitmarker_until = 0.0
        self._switch_flash = 0.0
        self._recoil = 0.0
        self.auto_fire = True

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
                try:
                    n_slot = comp.get_num_materials()
                except Exception:
                    n_slot = 1
                for s in range(max(1, n_slot)):
                    comp.set_material(s, m)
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
            "WorldGridMaterial": "/Game/OpenWorld/Materials/M_OW_Ground.M_OW_Ground",
            "M_OW_AsphaltDark": "/Game/OpenWorld/Materials/M_OW_Ground.M_OW_Ground",
            "M_OW_AsphaltFlat2": "/Game/OpenWorld/Materials/M_OW_Ground.M_OW_Ground",
            "M_OW_AsphaltFlat": "/Game/OpenWorld/Materials/M_OW_Ground.M_OW_Ground",
            "M_OW_T_Asphalt": "/Game/OpenWorld/Materials/M_OW_Ground.M_OW_Ground",
            "M_OW_Ground3": "/Game/OpenWorld/Materials/M_OW_Ground.M_OW_Ground",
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
                arm.set_editor_property("target_arm_length", 210.0)
                arm.set_editor_property("camera_lag_speed", 14.0)
                log("镜头：弹簧臂 -> %s" % (arm.get_editor_property("target_arm_length"),))
            # 越肩视角：socket_offset 在这个蓝图里写不进去，直接挪相机组件
            camc = self.pawn.get_component_by_class(unreal.CameraComponent)
            if camc:
                camc.set_editor_property("relative_location", unreal.Vector(0.0, 140.0, 50.0))
                log("镜头：相机偏移 -> %s" % (camc.get_editor_property("relative_location"),))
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
                if "ow_fill" in list(a.tags):
                    if lc:
                        try:
                            lc.set_editor_property("forward_shading_priority", 0)
                        except Exception:
                            pass
                    continue  # 补光保持自己的方向
                if lc:
                    lc.set_intensity(9.0)
                    lc.set_light_color(unreal.LinearColor(1.0, 0.87, 0.70, 1.0))
                    try:
                        lc.set_editor_property("forward_shading_priority", 1)
                    except Exception:
                        pass
                    try:
                        a.set_actor_rotation(unreal.Rotator(0.0, -34.0, 38.0), False)
                    except Exception:
                        pass
                    log("平行光 -> 9 lux / 34° 高角")
        except Exception as e:
            log("平行光调整失败: %r" % (e,))

        # 天光
        try:
            for a in gs.get_all_actors_of_class(world, unreal.SkyLight):
                lc = a.get_component_by_class(unreal.SkyLightComponent)
                if lc:
                    lc.set_intensity(3.4)
                    try:
                        lc.set_light_color(unreal.LinearColor(1.0, 0.93, 0.82, 1.0))
                    except Exception:
                        pass
                    try:
                        lc.set_editor_property("real_time_capture", True)
                        lc.recapture_sky()
                    except Exception:
                        pass
                    log("天光 -> 3.4 实时捕获")
        except Exception as e:
            log("天光调整失败: %r" % (e,))

        # 大气雾
        try:
            for a in gs.get_all_actors_of_class(world, unreal.ExponentialHeightFog):
                fc = a.get_component_by_class(unreal.ExponentialHeightFogComponent)
                if fc:
                    fc.set_editor_property("fog_density", 0.0075)
                    fc.set_editor_property("fog_height_falloff", 0.18)
                    fc.set_editor_property("start_distance", 800.0)
                    fc.set_editor_property("fog_inscattering_luminance",
                                           unreal.LinearColor(0.50, 0.43, 0.34, 1.0))
                    log("雾：密度 0.0075")
        except Exception as e:
            log("雾调整失败: %r" % (e,))

        # 后处理：对比 / 饱和 / 暗角 / 固定曝光
        try:
            for a in gs.get_all_actors_of_class(world, unreal.PostProcessVolume):
                s = a.settings
                for key, val in (
                    ("override_auto_exposure_min_brightness", True),
                    ("auto_exposure_min_brightness", 1.0),
                    ("override_auto_exposure_max_brightness", True),
                    ("auto_exposure_max_brightness", 1.0),
                    ("override_auto_exposure_bias", True),
                    ("auto_exposure_bias", 0.28),
                    ("override_color_saturation", True),
                    ("color_saturation", unreal.Vector4(0.92, 0.92, 0.94, 1.0)),
                    ("override_color_contrast", True),
                    ("color_contrast", unreal.Vector4(1.12, 1.12, 1.13, 1.0)),
                    ("override_color_gain", True),
                    ("color_gain", unreal.Vector4(1.04, 1.0, 0.94, 1.0)),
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
    # ---------- 声音 ----------
    def load_sounds(self):
        """把 /Game/OpenWorld/Audio 下的 SoundWave 读进内存（缺失就静音运行，不报错）。"""
        self.snd = {}
        self.snd_groups = {}
        base = "/Game/OpenWorld/Audio/"
        single = {
            "pistol": "S_OW_Pistol", "rifle": "S_OW_Rifle", "shotgun": "S_OW_Shotgun",
            "reload": "S_OW_Reload", "dry": "S_OW_DryFire", "hurt": "S_OW_Hurt",
            "pickup": "S_OW_Pickup", "heart": "S_OW_Heartbeat", "wind": "S_OW_Wind",
        }
        for k, n in single.items():
            try:
                a = unreal.load_asset(base + n)
                if a:
                    self.snd[k] = a
            except Exception:
                pass
        for key, prefix, cnt in (("zidle", "S_OW_ZIdle_", 6), ("zattack", "S_OW_ZAttack_", 4),
                                 ("zdie", "S_OW_ZDie_", 4), ("step", "S_OW_Step_", 5),
                                 ("hit", "S_OW_Hit_", 3)):
            lst = []
            for i in range(cnt):
                try:
                    a = unreal.load_asset("%s%s%02d" % (base, prefix, i))
                    if a:
                        lst.append(a)
                except Exception:
                    pass
            self.snd_groups[key] = lst
        log("音效：单条 %d 个，分组 %s" % (
            len(self.snd), {k: len(v) for k, v in self.snd_groups.items()}))

    def pick_snd(self, key):
        if key in (getattr(self, "snd_groups", None) or {}):
            lst = self.snd_groups.get(key) or []
            return random.choice(lst) if lst else None
        return (getattr(self, "snd", None) or {}).get(key)

    def play2d(self, key, vol=1.0, pitch=1.0):
        if getattr(self, "mute", False) or not getattr(self, "pawn", None):
            return
        s = self.pick_snd(key)
        if s is None:
            return
        try:
            unreal.GameplayStatics.play_sound2d(self.pawn, s, vol, pitch)
        except Exception as e:
            if not getattr(self, "_snd_err", False):
                self._snd_err = True
                log("播放声音失败: %r" % (e,))

    def play_at(self, key, loc, vol=1.0, pitch=1.0, max_dist=2600.0):
        """在世界某点播放，按距离手动衰减（没做衰减资产，直接用音量平方衰减）。"""
        if getattr(self, "mute", False) or not getattr(self, "pawn", None):
            return
        s = self.pick_snd(key)
        if s is None:
            return
        try:
            d = vlen(loc - self.pawn.get_actor_location())
            if d > max_dist:
                return
            k = 1.0 - d / max_dist
            unreal.GameplayStatics.play_sound_at_location(
                self.pawn, s, loc, unreal.Rotator(0.0, 0.0, 0.0), vol * k * k, pitch)
        except Exception as e:
            if not getattr(self, "_snd_err", False):
                self._snd_err = True
                log("播放声音失败: %r" % (e,))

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

        # 僵尸附加部件（脸/舌头）：按标签 OW_ZombiePart_<编号>_<k> 归到各自的身体上
        part_map = {}
        for a in self.find_by_tag(TAG_ZOMBIE_PART):
            lbl = str(a.get_actor_label() or "")
            if lbl.startswith("OW_ZombiePart_"):
                key = lbl[len("OW_ZombiePart_"):].rsplit("_", 1)[0]
                part_map.setdefault(key, []).append(a)

        for i, a in enumerate(self.find_by_tag(TAG_ZOMBIE)):
            ztype = ""
            for t in a.tags:
                t = str(t)
                if t.startswith("owztype_"):
                    ztype = t[8:]
            spec = ZOMBIE_TYPES.get(ztype)
            z = {
                "actor": a, "hp": ZOMBIE_HP, "alive": True, "state": "idle",
                "st_t": 0.0, "cd": random.uniform(0.0, 0.8), "dying": 0.0,
                "anim": "", "speed": ZOMBIE_SPEED * random.uniform(0.84, 1.14),
                "rate": random.uniform(0.88, 1.12), "avoid_t": 0.0,
                "avoid_side": 1.0 if i % 2 == 0 else -1.0, "probe_t": random.uniform(0, 0.7),
                "stuck_t": random.uniform(0.3, 0.9), "stuck_n": 0, "stuck_loc": None,
                "wall_n": None,
                "yaw": 0.0, "stagger": 0.0,
                "groan_t": random.uniform(1.0, 9.0),
                "type": ztype, "anim_map": None, "yaw_off": 0.0, "parts": [],
            }
            body_comp = a.skeletal_mesh_component
            z["comps"] = [body_comp] if body_comp else []
            if spec:
                z["anim_prefix"] = spec["prefix"]
                z["anim_base"] = spec["base"]
                z["anim_map"] = spec["anim"]
                z["hp"] = spec["hp"]
                z["speed"] = ZOMBIE_SPEED * spec["speed"] * random.uniform(0.84, 1.14)
                z["yaw_off"] = spec["yaw_off"]
                idx = str(a.get_actor_label() or "").replace("OW_Zombie_", "")
                z["parts"] = part_map.get(idx, [])
                for p in z["parts"]:
                    pc = p.skeletal_mesh_component
                    if pc:
                        z["comps"].append(pc)
            else:
                cols = ("zombie_a", "zombie_b", "zombie_c")
                self.apply_mat(a, MATS[cols[i % 3]])
            self.zombies.append(z)
            self._zmap[a] = z
            # 面部/舌头等部件也算这只僵尸的一部分：子弹打上去算命中，探路时不当墙
            for p in z["parts"]:
                self._zmap[p] = z
            self.set_anim(z, "idle", True, z["rate"] * 0.9)

        self.tracers = self.find_by_tag(TAG_TRACER)
        self.muzzles = self.find_by_tag(TAG_MUZZLE)
        self.gun = None
        self.guns = {}
        self._gun_hidden = {}
        self.pmesh = None
        self._p_anim = ""
        self._p_lock = 0.0
        self._muzzle_world = None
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
        self._rebuild_ignore()

        self.pmesh = self.pawn.get_component_by_class(unreal.SkeletalMeshComponent)
        self.p_anim_map = None
        self.p_anim_base = ""
        self.p_anim_prefix = ""
        self.p_grip = "HandGrip_R"
        swapped = self.swap_player_model()
        if not swapped:
            self.apply_mat(self.pawn, MATS["player"])
        try:
            self.pawn.set_editor_property("use_controller_rotation_yaw", True)
            cm = self.pawn.character_movement
            if cm:
                cm.set_editor_property("orient_rotation_to_movement", False)
        except Exception as e:
            log("朝向设置失败: %r" % (e,))
        if self.pmesh and not swapped:
            self.normalize_body()
        self.setup_look(world)

        # 接管相机：蓝图自带弹簧臂改不动，用自己摆位的 CameraActor
        cams = self.find_by_tag("ow_cam")
        self.cam_actor = cams[0] if cams else None
        self._cam_loc = None
        self._cam_rot = None
        if self.cam_actor:
            try:
                self.pc.set_view_target_with_blend(self.cam_actor, 0.0)
                log("已接管相机视口")
            except Exception as e:
                log("接管相机失败: %r" % (e,))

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
        self.kb.drain()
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
        self.load_sounds()
        self._step_acc = 0.0
        self._step_t = 0.0
        self._heart_t = 0.0
        try:
            self._self_test = "owtest" in (unreal.SystemLibrary.get_command_line() or "")
        except Exception:
            self._self_test = False
        self._ready = True
        self.play2d("wind", 0.32)
        try:
            unreal.SystemLibrary.print_string(
                self.world,
                "WASD 移动 · SHIFT 冲刺 · 右键机瞄 · 左键/F 开火 · R 换弹 · 1/2/3 或 Q 换枪 · E 拾取补给",
                True, False, unreal.LinearColor(1.0, 0.92, 0.55, 1.0), 12.0, "ow_hint")
        except Exception:
            pass
        log("会话开始 敌人=%d 补给=%d 区域=%d 曳光弹=%d 出生点=(%.0f,%.0f,%.0f)" % (
            len(self.zombies), len(self.crates), len(self.zones), len(self.tracers),
            self.spawn_point.x, self.spawn_point.y, self.spawn_point.z))
        return True

    def update_camera(self):
        """自己摆第三人称越肩相机：蓝图里的弹簧臂改不动，直接接管视口目标。"""
        if not self.cam_actor or not self.pc:
            return
        try:
            cr = self.pc.get_control_rotation()
            pitch = cr.pitch
            if pitch > 180.0:
                pitch -= 360.0
            rot = unreal.Rotator(0.0, pitch, cr.yaw)
            fwd = MATH.get_forward_vector(rot)
            right = MATH.get_right_vector(rot)
            up = MATH.get_up_vector(rot)
            pivot = self.pawn.get_actor_location() + unreal.Vector(0, 0, CAM_PIVOT_Z)
            want = pivot - fwd * CAM_BACK + right * CAM_SIDE + up * CAM_UP
            # 撞墙就拉近，别让镜头钻进楼里
            d, _, _, _ = self.trace(pivot, want, True)
            if d > 1.0:
                total = vlen(want - pivot)
                if total > 1.0:
                    k = max(0.2, (d - 25.0) / total)
                    want = pivot + (want - pivot) * k
            # 被墙顶到贴脸时把角色和枪藏掉，免得整个画面都是后脑勺
            close = vlen(want - pivot) < CAM_HIDE_DIST
            if close != getattr(self, "_cam_close", False):
                self._cam_close = close
                try:
                    if self.pmesh:
                        self.pmesh.set_hidden_in_game(close)
                    for parts in (self.guns or {}).values():
                        for a in parts:
                            if close:
                                a.set_actor_hidden_in_game(True)
                                self._gun_hidden[a] = True
                    if not close:
                        self.show_gun(self.weapons.index)
                except Exception as e:
                    if not getattr(self, "_cam_hide_err", False):
                        self._cam_hide_err = True
                        log("相机贴近隐藏失败: %r" % (e,))
            self.cam_actor.set_actor_location(want, False, False)
            self.cam_actor.set_actor_rotation(rot, False)
            self._cam_loc = want
            self._cam_rot = rot
        except Exception as e:
            if not getattr(self, "_cam_err", False):
                self._cam_err = True
                log("相机摆位失败: %r" % (e,))

    # ---------- 玩家角色模型 ----------
    def swap_player_model(self):
        """把蓝图里的 Mannequin 换成 Quaternius 幸存者（纯运行时，不改蓝图资产）。"""
        pm = PLAYER_MODEL
        if not pm or not self.pmesh:
            return False
        try:
            mesh = unreal.load_asset("%s/SkeletalMeshes/%s" % (pm["base"], pm["mesh"]))
            if not mesh:
                log("玩家模型缺失 %s" % pm["mesh"])
                return False
            self.pmesh.set_skeletal_mesh_asset(mesh)
            self.apply_mat(self.pawn, pm["mat"])
            cur = self.pmesh.get_editor_property("relative_rotation")
            self.pmesh.set_editor_property(
                "relative_rotation", unreal.Rotator(cur.roll, cur.pitch, pm["yaw"]))
            loc = self.pmesh.get_editor_property("relative_location")
            s = pm.get("scale", 1.0)
            self.pmesh.set_editor_property(
                "relative_location",
                unreal.Vector(loc.x + pm.get("x_off", 0.0), loc.y, loc.z))
            self.pmesh.set_editor_property("relative_scale3d", unreal.Vector(s, s, s))
            self.p_anim_map = pm["anim"]
            self.p_anim_base = pm["base"]
            self.p_anim_prefix = pm["prefix"]
            self.p_grip = pm.get("grip", "HandGrip_R")
            log("玩家模型已换成 %s（缩放 %.2f，握把 %s）" % (pm["mesh"], s, self.p_grip))
            return True
        except Exception as e:
            log("换玩家模型失败: %r" % (e,))
            return False

    def panim(self, key):
        """玩家动画：换过模型走 PP_<前缀>_<动作>，否则用 Mannequin 那套。"""
        amap = self.p_anim_map
        if not amap:
            return self.anim(key)
        real = amap.get(key)
        if not real:
            return None
        k = "PP_%s_%s" % (self.p_anim_prefix, real)
        if k not in self._anim_cache:
            self._anim_cache[k] = unreal.load_asset(
                "%s/SkeletalMeshes/%s" % (self.p_anim_base, k))
        return self._anim_cache[k]

    # ---------- 枪械模型 ----------
    def body_offset(self):
        """角色可见正面相对 actor +X 的偏航角（度）。用骨架插槽实测，不靠猜。"""
        try:
            m = self.pmesh
            l = m.get_socket_location("foot_l_Socket")
            r = m.get_socket_location("foot_r_Socket")
            pel = m.get_socket_location("pelvis")
            head = m.get_socket_location("head")
            right = vnorm(r - l)
            upv = vnorm(head - pel)
            f = unreal.Vector(right.y * upv.z - right.z * upv.y,
                              right.z * upv.x - right.x * upv.z,
                              right.x * upv.y - right.y * upv.x)
            if vlen(f) < 1e-3:
                return 0.0
            off = yaw_of(vnorm(f)) - self.pawn.get_actor_rotation().yaw
            return ((off + 180.0) % 360.0) - 180.0
        except Exception as e:
            log("身体朝向测量失败: %r" % (e,))
            return 0.0

    def normalize_body(self):
        """模板角色网格常带 -90° 偏航，会让枪指向身体侧面。量出来再转回去。"""
        off = self.body_offset()
        log("身体正面相对 actor 偏移 = %.1f°" % off)
        if abs(off) < 20.0:
            return
        try:
            cur = self.pmesh.get_editor_property("relative_rotation")
            yaw = cur.yaw - off
            self.pmesh.set_editor_property(
                "relative_rotation", unreal.Rotator(cur.roll, cur.pitch, yaw))
            log("网格体朝向修正 %.1f -> %.1f，修正后偏移 %.1f°" % (
                cur.yaw, yaw, self.body_offset()))
        except Exception as e:
            log("网格体朝向修正失败: %r" % (e,))

    def gun_rot(self):
        """枪的朝向：偏航跟控制旋转（准星方向），俯仰跟瞄准角度。"""
        try:
            cr = self.pc.get_control_rotation()
        except Exception:
            cr = self.pawn.get_actor_rotation()
        pitch = cr.pitch
        if pitch > 180.0:
            pitch -= 360.0
        pitch = max(-55.0, min(55.0, pitch))
        return unreal.Rotator(0.0, pitch, cr.yaw)

    def attach_gun(self):
        mesh = self.pawn.get_component_by_class(unreal.SkeletalMeshComponent)
        if not mesh:
            log("找不到玩家骨骼网格，枪挂不上")
            return
        self.pmesh = mesh
        self.guns = {}
        self._gun_hidden = {}
        for a in self.find_by_tag(TAG_GUN):
            try:
                lbl = a.get_actor_label() or ""
            except Exception:
                lbl = ""
            if not lbl.startswith("OW_Gun"):
                continue
            try:
                gidx = int(lbl[6:].split("_")[0])
            except Exception:
                continue
            try:
                a.set_mobility(unreal.ComponentMobility.MOVABLE)
                a.attach_to_component(mesh, getattr(self, "p_grip", "HandGrip_R"),
                                      unreal.AttachmentRule.SNAP_TO_TARGET,
                                      unreal.AttachmentRule.SNAP_TO_TARGET,
                                      unreal.AttachmentRule.KEEP_WORLD, False)
                a.set_actor_hidden_in_game(True)
                self._gun_hidden[a] = True
                self.guns.setdefault(gidx, []).append(a)
            except Exception as e:
                log("挂零件失败 %s: %r" % (lbl, e))
        for k in self.guns:
            self.guns[k].sort(key=lambda x: x.get_actor_label() or "")
        self.gun_attached = True
        log("枪械零件挂载: %s" % ({k: len(v) for k, v in self.guns.items()},))
        self._rebuild_ignore()
        self.show_gun(self.weapons.index)

    def gun_geom(self, gidx):
        """返回 [(偏移 cm, 额外缩放)]，与 self.guns[gidx] 的零件顺序一一对应。"""
        if not ow_gundef or gidx not in ow_gundef.GUNS:
            return []
        return [(p[3], 1.0) for p in ow_gundef.GUNS[gidx]["parts"]]

    def show_gun(self, idx):
        for gidx, parts in self.guns.items():
            hidden = (gidx != idx)
            for a in parts:
                if self._gun_hidden.get(a) == hidden:
                    continue
                try:
                    a.set_actor_hidden_in_game(hidden)
                    self._gun_hidden[a] = hidden
                except Exception:
                    pass

    def update_gun(self):
        """每帧把当前武器的零件摆到手上：位置 = 握把插槽 + 枪自身朝向下的偏移。"""
        if not self.pmesh or not self.guns:
            return
        base = None
        rot = None
        for sock in (getattr(self, "p_grip", "HandGrip_R"), "HandGrip_R", "hand_r"):
            try:
                base = self.pmesh.get_socket_location(sock)
                rot = self.pmesh.get_socket_rotation(sock)
            except Exception:
                base = None
                rot = None
            if base is not None:
                break
        if base is None:
            return
        # 枪口永远对准星方向：位置跟手，朝向跟瞄准（插槽自身的轴向在各种动画里不可靠）
        try:
            cr = self.pc.get_control_rotation()
            pitch = cr.pitch
            if pitch > 180.0:
                pitch -= 360.0
            pitch = max(-45.0, min(45.0, pitch))
            rot = unreal.Rotator(0.0, pitch, cr.yaw)
        except Exception:
            pass
        if not getattr(self, "_gun_rot_logged", False):
            self._gun_rot_logged = True
            try:
                sr = self.pmesh.get_socket_rotation("HandGrip_R")
                log("枪朝向：改用控制朝向 yaw=%.1f pitch=%.1f（插槽 yaw=%.1f pitch=%.1f）" % (
                    rot.yaw, rot.pitch, sr.yaw, sr.pitch))
            except Exception:
                pass
        fwd = MATH.get_forward_vector(rot)
        right = MATH.get_right_vector(rot)
        up = MATH.get_up_vector(rot)
        # 幸存者模型没有开火动画，用程序化的后坐表现：枪身后坐、枪口上跳，0.1 秒内回正
        k = max(0.0, (getattr(self, "_recoil_until", 0.0) - time.time()) / 0.10)
        if k > 0.0:
            base = base - fwd * (7.0 * k) + up * (2.5 * k)
            rot = unreal.Rotator(0.0, pitch + 8.0 * k, rot.yaw)
            fwd = MATH.get_forward_vector(rot)
            right = MATH.get_right_vector(rot)
            up = MATH.get_up_vector(rot)
        idx = self.weapons.index
        mz = 40.0
        gs = GUN_SCALE
        if ow_gundef and idx in ow_gundef.GUNS:
            mz = ow_gundef.GUNS[idx].get("muzzle", 40.0)
            gs = GUN_SCALE * ow_gundef.GUNS[idx].get("scale", 1.0)
        self._muzzle_world = base + fwd * (mz * gs) + up * 5.0
        parts = self.guns.get(idx) or []
        geom = self.gun_geom(idx)
        for i, a in enumerate(parts):
            if i >= len(geom):
                break
            off, sc = geom[i]
            try:
                a.set_actor_location(
                    base + fwd * (off[0] * gs) + right * (off[1] * gs)
                    + up * (off[2] * gs), False, False)
                a.set_actor_rotation(rot, False)
                a.set_actor_scale3d(unreal.Vector(gs * sc, gs * sc, gs * sc))
            except Exception as e:
                if not getattr(self, "_gun_err", False):
                    self._gun_err = True
                    log("摆枪失败: %r" % (e,))

    # ---------- 玩家动画 ----------
    def player_anim_prefix(self):
        return "p" if self.weapons.index == 0 else "r"

    def play_player_anim(self, name, loop=True, rate=1.0, force=False):
        if not self.pmesh:
            return False
        if self._p_anim == name and not force:
            return True
        try:
            seq = self.panim(name)
            if not seq:
                # 幸存者模型没有开火动画：保持当前持枪姿势，不报错也不锁状态
                if not (self.p_anim_map and name.endswith("_fire")):
                    log("玩家动画缺失 %s" % name)
                return False
            self.pmesh.play_animation(seq, loop)
            self.pmesh.set_play_rate(rate)
            if rate == 0.0:
                # 静止持枪：把走路循环冻在起始帧，得到一个"低姿待命"的静态姿势
                try:
                    self.pmesh.set_position(0.0, False)
                except Exception:
                    pass
            self._p_anim = name
            return True
        except Exception as e:
            log("玩家动画失败 %s: %r" % (name, e))
            return False

    def update_player_anim(self, dt):
        if not self.pmesh or self.dead:
            return
        pre = self.player_anim_prefix()
        if self._p_lock > 0.0:
            self._p_lock -= dt
            if self._p_lock > 0.0:
                return
            self._p_anim = ""
        try:
            v = self.pawn.get_velocity()
            speed = math.sqrt(v.x * v.x + v.y * v.y)
        except Exception:
            speed = 0.0
        moving = speed > 80.0
        if moving:
            want = pre + "_jog"
            rate = 1.0
        else:
            # 站定就双手持枪待命（机瞄站姿），从越肩镜头能看到枪在身前
            want = pre + "_idle"
            rate = 1.0
        self.play_player_anim(want, True, rate)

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
        self.cam_actor = None
        self._cam_loc = None
        self._cam_rot = None
        self.guns = {}
        self._gun_hidden = {}
        self.pmesh = None
        self._p_anim = ""
        self._p_lock = 0.0
        self._muzzle_world = None

    # ---------- 战斗 ----------
    def muzzle_pos(self):
        if self._muzzle_world is not None:
            return self._muzzle_world
        try:
            return self.pawn.get_actor_location() + unreal.Vector(0, 0, 62)
        except Exception:
            return self.pawn.get_actor_location()

    def trace(self, start, end, cam=False, normal=False, ignore_more=None):
        """真实射线，返回 (撞墙距离, 命中Actor, 命中点, 骨骼名)。打空返回全 0。
        cam=True 时额外忽略僵尸（相机不该被贴脸的敌人顶进角色身体里）。
        normal=True 时改成返回五元组，末尾多一个撞击法线。
        ignore_more：再忽略一批 actor（僵尸探路时必须忽略自己，否则射线起点就在自己身体里）。

        性能注意：这里**不用** to_dict()。一帧要打十几到几十条射线，to_dict 会把整个
        HitResult 结构翻成 Python 字典，是最大的隐形开销之一。to_tuple() 快得多。"""
        ignore = list(getattr(self, "_ign_base", ()))
        if cam:
            for z in (getattr(self, "zombies", None) or []):
                ignore.append(z["actor"])
                ignore.extend(z.get("parts", []))
        if ignore_more:
            ignore.extend(ignore_more)
        try:
            hr = unreal.SystemLibrary.line_trace_single(
                self.world, start, end, unreal.TraceTypeQuery.TRACE_TYPE_QUERY1,
                False, ignore, unreal.DrawDebugTrace.NONE, True)
            if not hr:
                return (0.0, None, None, "", None) if normal else (0.0, None, None, "")
            # 元组字段（实测）：0=blocking_hit 3=distance 5=location 9=hit_actor 10=impact_normal
            t = hr.to_tuple()
            if normal:
                return (float(t[0] and t[3] or 0.0), t[9], t[5], "", t[10])
            return (float(t[0] and t[3] or 0.0), t[9], t[5], "")
        except Exception as e:
            if not getattr(self, "_trace_err", False):
                self._trace_err = True
                log("射线失败: %r" % (e,))
            return (0.0, None, None, "", None) if normal else (0.0, None, None, "")

    def _rebuild_ignore(self):
        """把"打射线时永远要忽略的 actor"缓存起来，避免每条射线都重建列表。"""
        lst = [a for a in (getattr(self, "pawn", None),) if a]
        for parts in (getattr(self, "guns", None) or {}).values():
            lst.extend(parts)
        lst.extend(getattr(self, "tracers", None) or [])
        lst.extend(getattr(self, "muzzles", None) or [])
        self._ign_base = lst

    def free_dist(self, origin, direction, length, ignore=None):
        """沿 direction 能走多远不撞墙；打空或撞到的是僵尸，都按整段 length 算。"""
        wd, wa, _, _ = self.trace(origin, origin + direction * length, ignore_more=ignore)
        if wd > 1.0 and self._zmap.get(wa) is None:
            return wd
        return length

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
            if w.reserve[w.index] <= 0:
                self.play2d("dry", 0.7)
            self.start_reload()
            return
        w.ammo[w.index] -= 1
        w.cooldown = 60.0 / cfg["rpm"]
        self.shots += 1
        self._recoil_until = time.time() + 0.10
        self.play2d(("pistol", "rifle", "shotgun")[w.index], 0.85,
                    random.uniform(0.96, 1.05))
        try:
            if self.play_player_anim(self.player_anim_prefix() + "_fire", False, 1.0, True):
                self._p_lock = 0.16
        except Exception:
            pass

        cam_loc = self._cam_loc or self.cam.get_camera_location()
        cam_rot = self._cam_rot or self.cam.get_camera_rotation()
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
            # 射线直接打到敌人（网格体有碰撞）也算命中。
            # 胖僵尸的身体表面比"身体中心"靠前 50cm 以上，旧逻辑会把它当成"被墙挡住"，必须排除
            zdir = self._zmap.get(wall_actor) if wall_actor is not None else None
            if zdir is not None and zdir["alive"]:
                blocked = False
                z, zdist = zdir, wall_d
            if p == 0 and self.shots <= 8:
                try:
                    hd = -1.0
                    if zdir is not None and wall_pt is not None:
                        hb = zdir["comps"][0].get_socket_location("Head")
                        hd = vlen(wall_pt - hb)
                        log("DBG 命中点=(%.0f,%.0f,%.0f) 头骨=(%.0f,%.0f,%.0f) 头距=%.0f 类型=%s" % (
                            wall_pt.x, wall_pt.y, wall_pt.z, hb.x, hb.y, hb.z, hd, zdir.get("type")))
                    log("开火#%d %s 瞄准=(%.2f,%.2f,%.2f) 锥内目标=%s 距=%.0f 射线=%0.f 撞=%s 骨=%s 遮挡=%s" % (
                        self.shots, cfg["name"], aim.x, aim.y, aim.z,
                        "有" if z else "无", zdist, wall_d,
                        (wall_actor.get_actor_label() if wall_actor else "-"),
                        bone or "-", "是" if blocked else "否"))
                except Exception:
                    pass

            if z is not None and not blocked:
                head = "head" in (bone or "").lower()
                if not head:
                    # 新僵尸模型的物理体很粗（打头也报 Torso/Body），
                    # 改用命中点到"头部中心"（颈关节沿骨骼朝上 20cm）的距离判定爆头
                    try:
                        hpt = wall_pt if (zdir is not None and wall_d > 1.0) else (
                            cam_loc + aim * max(zdist, 1.0))
                        comp = z["comps"][0]
                        hb = comp.get_socket_location("Head")
                        upv = MATH.get_up_vector(comp.get_socket_rotation("Head"))
                        head = vlen(hpt - (hb + upv * 20.0)) < HEAD_RADIUS
                    except Exception:
                        pass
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
            if impact is not None:
                self.play_at("hit", impact, 0.9, random.uniform(0.9, 1.15))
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
        self.play_at("zdie", z["actor"].get_actor_location(), 1.0, random.uniform(0.9, 1.05))

    def start_reload(self):
        w = self.weapons
        cfg = w.cfg
        if w.reloading > 0 or w.ammo[w.index] >= cfg["mag"] or w.reserve[w.index] <= 0:
            return
        w.reloading = cfg["reload"]
        w.reload_slot = w.index
        self.play2d("reload", 0.7)
        try:
            self.play_player_anim(self.player_anim_prefix() + "_reload", False, 1.0, True)
            self._p_lock = cfg["reload"]
        except Exception:
            pass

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
        self.show_gun(idx)
        self.play2d("dry", 0.45, 1.15)
        self._p_anim = ""
        self._p_lock = 0.0
        log("换枪 -> %s" % WEAPONS[idx]["name"])
        try:
            unreal.SystemLibrary.print_string(
                self.world, "▸ " + WEAPONS[idx]["name"], True, False,
                unreal.LinearColor(1.0, 0.85, 0.3, 1.0), 1.0, "ow_swap")
        except Exception:
            pass

    def zanim(self, z, name):
        """取僵尸动画：poly 模型走 PP_<前缀>_<动作>，否则用 Mannequin 那套。"""
        amap = z.get("anim_map")
        if not amap:
            return self.anim(name)
        real = amap.get(name)
        if not real:
            return None
        key = "PP_%s_%s" % (z.get("anim_prefix", ""), real)
        if key not in self._anim_cache:
            self._anim_cache[key] = unreal.load_asset(
                "%s/SkeletalMeshes/%s" % (z.get("anim_base", ""), key))
        return self._anim_cache[key]

    def set_anim(self, z, name, loop=True, rate=1.0):
        if z["anim"] == name:
            return
        seq = self.zanim(z, name)
        if not seq:
            if z.get("anim_map"):
                log("僵尸动画缺失 %s/%s" % (z.get("type"), name))
            return
        pos = random.uniform(0.0, 1.1) if loop else 0.0
        for comp in z["comps"]:
            try:
                comp.play_animation(seq, loop)
                comp.set_play_rate(rate)
                if loop:
                    comp.set_position(pos, False)
            except Exception as e:
                log("动画切换失败 %s: %r" % (name, e))
                break
        z["anim"] = name

    def face_zombie(self, z, yaw):
        try:
            z["actor"].set_actor_rotation(
                unreal.Rotator(0.0, 0.0, yaw + z.get("yaw_off", 0.0)), False)
        except Exception:
            pass

    def hide_zombie(self, z):
        try:
            z["actor"].set_actor_hidden_in_game(True)
        except Exception:
            pass
        for p in z.get("parts", []):
            try:
                p.set_actor_hidden_in_game(True)
            except Exception:
                pass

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
        if getattr(self, "passive_zombies", False):
            return  # 截图/调试用：敌人原地不动
        # 同屏最多 3 只同时进攻，避免被围死后毫无操作空间
        attackers = sum(1 for z in self.zombies if z["alive"] and z["state"] == "attack")
        # 本帧位置快照：分离循环里 O(n²) 反复调 get_actor_location 是主要开销之一
        self._zframe = getattr(self, "_zframe", 0) + 1
        frame = self._zframe
        pos_now = {}
        for z in self.zombies:
            if z["alive"]:
                try:
                    pos_now[z["actor"]] = z["actor"].get_actor_location()
                except Exception:
                    pass
        for zi, z in enumerate(self.zombies):
            if not z["alive"]:
                if z["dying"] > 0:
                    z["dying"] -= dt
                    if z["dying"] <= 0:
                        self.hide_zombie(z)
                continue

            a = z["actor"]
            loc = pos_now.get(a) or a.get_actor_location()
            delta = player_loc - loc
            dist = vlen(delta)
            z["cd"] = max(0.0, z["cd"] - dt)
            z["groan_t"] -= dt
            if z["groan_t"] <= 0.0:
                z["groan_t"] = random.uniform(5.0, 12.0)
                if dist < 3200.0:
                    self.play_at("zidle", loc, 0.5, random.uniform(0.85, 1.1))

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
                        self.play2d("hurt", 0.85, random.uniform(0.9, 1.1))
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
                    self.play_at("zattack", loc, 0.9, random.uniform(0.9, 1.1))
                else:
                    if z["anim"] != "idle":
                        z["anim"] = ""
                        self.set_anim(z, "idle", True, z["rate"])
                self.face_zombie(z, z["yaw"])
                continue

            # 追击：直线 + 绕障 + 互相分离
            flat = unreal.Vector(delta.x, delta.y, 0.0)
            n = vnorm(flat)
            origin = loc + unreal.Vector(0, 0, 70.0)
            # 探路射线必须忽略自己：起点就在自己身体里，不然永远先撞到自己，等于没有墙
            self_ign = [a] + z.get("parts", [])
            z["probe_t"] -= dt
            # 探路要打 1~3 条射线，是最贵的部分：按僵尸下标错开，每帧只让一部分僵尸探路
            if z["probe_t"] <= 0.0 and (frame + zi) % 2 == 0:
                z["probe_t"] = 0.45
                # 前方被挡：比较左前、右前哪边更空，就往哪边绕（不再左右来回抖）
                if self.free_dist(origin, n, 230.0, self_ign) < 229.0:
                    dl = self.free_dist(origin, vrot(n, -55.0), 340.0, self_ign)
                    dr = self.free_dist(origin, vrot(n, 55.0), 340.0, self_ign)
                    if abs(dl - dr) < 45.0:
                        side = z["avoid_side"]
                    else:
                        side = -1.0 if dl > dr else 1.0
                    z["avoid_side"] = side
                    z["avoid_t"] = 0.9
            # 卡住检测：半秒没挪窝就换边，并加大绕行角度贴着墙走
            z["stuck_t"] -= dt
            if z["stuck_t"] <= 0.0:
                z["stuck_t"] = 0.6
                prev = z["stuck_loc"]
                moved = (math.hypot(loc.x - prev.x, loc.y - prev.y) if prev else 999.0)
                z["stuck_loc"] = loc
                z["stuck_n"] = z["stuck_n"] + 1 if moved < 28.0 else 0
                if z["stuck_n"] >= 2:
                    z["stuck_n"] = 0
                    z["avoid_side"] = -z["avoid_side"]
                    z["avoid_t"] = 2.0
            if z["avoid_t"] > 0:
                z["avoid_t"] -= dt
                ang = 88.0 if z["avoid_t"] > 1.2 else 58.0
                n = vrot(n, ang * z["avoid_side"])

            step = z["speed"] * dt
            mv = n * step
            # 贴墙滑行：面前 45cm 内有墙就不往墙里钻，只保留沿墙的那部分位移。
            # 正在绕行时每帧检测（此时最容易蹭墙），平时每 3 帧一次，法线缓存下来继续用
            if z["avoid_t"] > 0 or (frame + zi) % 3 == 0:
                wd, wa, _, _, wn = self.trace(origin, origin + n * (step + 45.0),
                                              normal=True, ignore_more=self_ign)
                z["wall_n"] = wn if (wd > 1.0 and self._zmap.get(wa) is None) else None
            wn = z.get("wall_n")
            if wn is not None:
                into = mv.x * wn.x + mv.y * wn.y
                if into < 0.0:
                    mv = unreal.Vector(mv.x - into * wn.x, mv.y - into * wn.y, 0.0)
                    if z["avoid_t"] < 0.5:
                        z["avoid_t"] = 0.5
            new_loc = loc + mv
            try:
                # 分离：避免叠成一坨
                for z2 in self.zombies:
                    if z2 is z or not z2["alive"]:
                        continue
                    p2 = pos_now.get(z2["actor"])
                    dd = new_loc - p2
                    dd.z = 0.0
                    dl = vlen(dd)
                    if 1.0 < dl < 95.0:
                        new_loc = new_loc + vnorm(dd) * (95.0 - dl) * 0.45
                a.set_actor_location(new_loc, False, False)
                self.face_zombie(z, z["yaw"])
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
            comp.play_animation(self.panim("death"), False)
            self._p_anim = "death"
        except Exception:
            pass

    def respawn(self):
        self.hp = 100.0
        self.dead = False
        self._since_hurt = 99.0
        self._p_anim = ""
        self._p_lock = 0.0
        try:
            self.pawn.set_actor_location(self.spawn_point, False, False)
            self.pawn.set_actor_rotation(unreal.Rotator(0.0, -90.0, 0.0), False)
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
        self.play2d("pickup", 0.8)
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
    def _prof(self, name, t0):
        """分区计时（-owprof 时才累加），用来判断每帧脚本时间花在哪。"""
        if not getattr(self, "_prof_on", False):
            return
        d = (time.perf_counter() - t0) * 1000.0
        self._prof_acc[name] = self._prof_acc.get(name, 0.0) + d

    def hud_tick(self, dt):
        """HUD 不必每帧重画：50ms 一次，肉眼无差别，但省掉大量 print_string 开销。"""
        self._hud_acc = getattr(self, "_hud_acc", 0.0) + dt
        if self._hud_acc >= 0.05:
            self._hud_acc = 0.0
            self.hud()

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
        # 帧率统计按真实帧间隔算（下面的 dt 会被限幅，不能拿来算）
        raw = dt
        self._fps_n = getattr(self, "_fps_n", 0) + 1
        self._fps_t = getattr(self, "_fps_t", 0.0) + (raw if raw > 0 else 0.0)
        if self._fps_t >= 1.0:
            self.fps = self._fps_n / self._fps_t
            self._fps_n = 0
            self._fps_t = 0.0
        if dt <= 0 or dt > 0.5:
            dt = 0.016
        _t_start = time.perf_counter()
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

        # 落地诊断（只跑一次）：确认玩家到底踩在什么上面
        self._floor_t = getattr(self, "_floor_t", 0.0) + dt
        if self._floor_t > 3.0 and not getattr(self, "_floor_logged", False):
            self._floor_logged = True
            try:
                cm = self.pawn.character_movement
                cap = self.pawn.get_component_by_class(unreal.CapsuleComponent)
                fr = cm.current_floor
                hr = fr.hit_result.to_tuple()
                fa = hr[9]
                log("落地诊断 z=%.1f 半高=%.1f 模式=%s 地板=%s 地板z=%.1f 阻断=%s" % (
                    self.pawn.get_actor_location().z,
                    cap.get_scaled_capsule_half_height() if cap else -1.0,
                    cm.movement_mode,
                    fa.get_actor_label() if fa else "无",
                    hr[5].z, hr[0]))
            except Exception as e:
                log("落地诊断失败: %r" % (e,))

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

        # 机瞄（右键收束准星与视野）——鼠标键也走 Win32
        self._ads = kb.down("RMB")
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

        _tp = time.perf_counter()
        self.update_camera()
        self._prof("相机", _tp)

        if self.dead:
            _tp = time.perf_counter()
            self.update_gun()
            self._prof("枪", _tp)
            self.hud_tick(dt)
            return

        # 开火：鼠标左键（F 键备用，鼠标失灵时也能打）
        if kb.down("LMB") or kb.down("F"):
            cfg = w.cfg
            if cfg["auto"] or w.cooldown <= 0:
                _tp = time.perf_counter()
                self.fire()
                self._prof("开火", _tp)

        _tp = time.perf_counter()
        self.update_gun()
        self._prof("枪", _tp)
        _tp = time.perf_counter()
        self.update_player_anim(dt)
        self._prof("玩家动画", _tp)

        # 脚步声：按走过的距离触发
        try:
            v = self.pawn.get_velocity()
            sp = math.sqrt(v.x * v.x + v.y * v.y)
            if sp > 60.0:
                self._step_acc += sp * dt
                stride = 215.0 if sp > 620.0 else 165.0
                if self._step_acc >= stride:
                    self._step_acc = 0.0
                    self.play2d("step", 0.26, random.uniform(0.9, 1.1))
            else:
                self._step_acc = min(self._step_acc, 120.0)
        except Exception:
            pass
        # 心跳：残血时提醒
        if self.hp < 35.0 and not self.dead:
            self._heart_t -= dt
            if self._heart_t <= 0.0:
                self._heart_t = 0.95
                self.play2d("heart", 0.55)

        self._scan_t += dt
        if self._scan_t > 0.35:
            self._scan_t = 0.0
            self.scan_around(self.pawn.get_actor_location())

        if kb.pressed("E"):
            self.try_loot(self.pawn.get_actor_location())

        # 无窗口自测：锁定一只最近的敌人并持续把准星压上去
        if self._self_test:
            self._st_t += dt
            self._st_hold -= dt
            if self._st_hold <= 0.0 or self._st_target is None or not self._st_target["alive"]:
                self._st_hold = 3.0
                best, bd = None, 1e9
                pl = self.pawn.get_actor_location()
                for z in self.zombies:
                    if not z["alive"]:
                        continue
                    d = vlen(z["actor"].get_actor_location() - pl)
                    if d < bd:
                        bd, best = d, z
                self._st_target = best
            t = self._st_target
            if t is not None and t["alive"] and not getattr(self, "freeze_aim", False):
                try:
                    cam_loc = self._cam_loc or self.cam.get_camera_location()
                    zp = t["actor"].get_actor_location() + unreal.Vector(0, 0, 92.0)
                    if getattr(self, "_aim_head", False):
                        # -owhead：瞄准头部（颈关节再往上 25cm 才是头骨中心），验证新僵尸模型的爆头判定
                        try:
                            zp = t["comps"][0].get_socket_location("Head") + unreal.Vector(0, 0, 25.0)
                        except Exception:
                            pass
                    r = MATH.find_look_at_rotation(cam_loc, zp)
                    p = r.pitch
                    if p > 180.0:
                        p -= 360.0
                    p = max(-25.0, min(25.0, p))
                    self.pc.set_control_rotation(unreal.Rotator(r.roll, p, r.yaw))
                except Exception:
                    pass
            if self._st_t >= 0.22 and getattr(self, "auto_fire", True):
                self._st_t = 0.0
                self.fire()

        _tp = time.perf_counter()
        self.update_zombies(dt, self.pawn.get_actor_location())
        self._prof("僵尸", _tp)
        _tp = time.perf_counter()
        self.hud_tick(dt)
        self._prof("HUD", _tp)

        # 临时诊断：骨骼动画是否真的在播（-owzdbg 开启）
        if getattr(self, "_dbg", False):
            self._dbg_t = getattr(self, "_dbg_t", 0.0) - dt
            if self._dbg_t <= 0.0:
                self._dbg_t = 1.5
                try:
                    z = self.zombies[0]
                    c = z["comps"][0]
                    h = c.get_socket_location("Head")
                    log("DBG 僵尸0 %s 状态=%s 动画=%s 播放=%s 位置=%.2f 头=(%.0f,%.0f,%.0f)" % (
                        z.get("type"), z["state"], z["anim"], c.is_playing(), c.get_position(),
                        h.x, h.y, h.z))
                except Exception as e:
                    log("DBG 僵尸失败 %r" % (e,))
                try:
                    m = self.pmesh
                    h = m.get_socket_location("Head")
                    cl = self._cam_loc or self.cam.get_camera_location()
                    pl = self.pawn.get_actor_location()
                    ws = m.get_world_scale()
                    log("DBG 玩家 动画=%s 播放=%s 位置=%.2f 头=(%.0f,%.0f,%.0f) 模式=%s 网格=%s 缩放=(%.2f,%.2f,%.2f) 相机距=%.0f 贴近隐藏=%s" % (
                        self._p_anim, m.is_playing(), m.get_position(), h.x, h.y, h.z,
                        m.get_animation_mode(), m.get_skeletal_mesh_asset().get_name(),
                        ws.x, ws.y, ws.z, vlen(cl - pl), getattr(self, "_cam_close", False)))
                except Exception as e:
                    log("DBG 玩家失败 %r" % (e,))

        self._ms_sum = getattr(self, "_ms_sum", 0.0) + (time.perf_counter() - _t_start) * 1000.0
        self._ms_n = getattr(self, "_ms_n", 0) + 1
        self._log_t += dt
        if self._log_t > 5.0:
            self._log_t = 0.0
            nf = max(1, self._ms_n)
            ms = self._ms_sum / nf
            self._ms_sum = 0.0
            self._ms_n = 0
            log("状态 hp=%.0f %s 弹药=%d/%d 射击=%d 命中=%d 爆头=%d 击杀=%d 存活=%d 区域=%s 补给=%.0fm 帧率=%.0f 每帧脚本=%.1fms" % (
                self.hp, w.cfg["name"], w.ammo[w.index], w.reserve[w.index],
                self.shots, self.hits, self.heads, self.kills,
                sum(1 for z in self.zombies if z["alive"]), self.zone_name, self.crate_dist,
                getattr(self, "fps", 0.0), ms))
            if getattr(self, "_prof_on", False) and self._prof_acc:
                seg = " ".join("%s=%.2f" % (k, v / nf) for k, v in
                               sorted(self._prof_acc.items(), key=lambda kv: -kv[1]))
                log("分区耗时(ms/帧) " + seg)
                self._prof_acc = {}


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
        try:
            cmd = unreal.SystemLibrary.get_command_line() or ""
            _game._dbg = "owzdbg" in cmd
            _game._aim_head = "owhead" in cmd
            _game._prof_on = "owprof" in cmd
            _game._prof_acc = {}
        except Exception:
            _game._dbg = False
            _game._aim_head = False
            _game._prof_on = False
            _game._prof_acc = {}
        log("OW 运行时已启动 v0.2 键盘=%s" % ("Win32" if _game.kb.ok else "UE轮询"))


def stop():
    if _handle[0] is not None:
        unreal.unregister_ticker_callback(_handle[0])
        _handle[0] = None


start()
















