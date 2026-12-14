# -*- coding: utf-8 -*-
"""用 Sculta 生成三把枪的真实几何（每把两个 part：金属件 + 木/聚合物件）。

坐标约定（和 ow_gundef.py 一致）：
  单位 m，X = 枪口方向，Y = 右，Z = 上，原点 = 握把中心（手的位置）。
导出后 UE 导入成 cm，原点不变，可以直接挂到手上。

用法：python Scripts/ow/gen_guns.py
产物：Scripts/ow/assets/guns/SM_OW_Gun_<Name>.{sculta,glb} + guns_index.json
"""
import json
import os
import subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(os.path.dirname(HERE))
OUT_DIR = os.path.join(HERE, "assets", "guns")

METAL_MAT = 'mat("M_OW_T_GunMetal", color=(0.16,0.16,0.17), metallic=0.85, roughness=0.38)'
DARK_MAT = 'mat("M_OW_T_GunDark", color=(0.05,0.05,0.055), metallic=0.15, roughness=0.60)'
WOOD_MAT = 'mat("M_OW_T_GunWood", color=(0.30,0.17,0.08), metallic=0.0, roughness=0.55)'


def cyl_x(r, length, x, z, segs=12):
    """沿 X 轴的圆柱，中心在 (x, 0, z)。"""
    return "cyl(%s, %s, segs=%d) | rot(0,90,0) | move(%s, 0, %s)" % (
        f(r), f(length), segs, f(x), f(z))


def f(v):
    s = ("%.4f" % v).rstrip("0").rstrip(".")
    return s if s not in ("-0", "") else "0"


def profile_xz(points, half_thick):
    """把 (x, z) 轮廓挤出成沿 Y 厚 2*half_thick 的实体。"""
    pts = ",".join("(%s,%s)" % (f(x), f(z)) for x, z in points)
    return "extrude2d([%s], %s, %s) | rot(90,0,0)" % (pts, f(-half_thick), f(half_thick))


def union(parts):
    return parts[0] + "".join(" | add(%s)" % p for p in parts[1:])


def pistol():
    L = ['units("m")']
    # ---- 金属件：套筒 / 枪身 / 枪管 / 瞄具 / 扳机 ----
    L.append("slide = box(0.205, 0.028, 0.034, at=(0.070, 0, 0.087))")
    L.append("slide = slide | cut(box(0.034, 0.012, 0.014, at=(0.052, 0.012, 0.096)))")   # 抛壳窗
    L.append("slide = slide | cut(box(0.006, 0.030, 0.026, at=(-0.020, 0, 0.087)))")      # 套筒后部防滑槽
    L.append("frame = box(0.150, 0.026, 0.024, at=(0.045, 0, 0.058))")
    L.append("barrel = " + cyl_x(0.0065, 0.020, 0.178, 0.087))
    L.append("fsight = box(0.006, 0.004, 0.007, at=(0.160, 0, 0.1075))")
    L.append("rsight = box(0.008, 0.018, 0.007, at=(-0.022, 0, 0.1075))")
    L.append("hammer = box(0.010, 0.008, 0.014, at=(-0.037, 0, 0.092))")
    L.append("guard_b = box(0.052, 0.010, 0.005, at=(0.050, 0, 0.030))")
    L.append("guard_f = box(0.005, 0.010, 0.022, at=(0.076, 0, 0.040))")
    L.append("trigger = box(0.006, 0.006, 0.018, at=(0.048, 0, 0.042))")
    parts = ["slide", "frame", "barrel", "fsight", "rsight", "hammer", "guard_b", "guard_f", "trigger"]
    L.append("metal = " + union(parts))
    L.append("metal = metal | smooth(angle=30) | " + METAL_MAT)
    # ---- 聚合物件：握把 + 弹匣底板 ----
    L.append("grip = " + profile_xz([(0.016, 0.048), (-0.026, 0.048), (-0.048, -0.055), (-0.006, -0.055)], 0.014))
    L.append("magbase = box(0.046, 0.028, 0.008, at=(-0.028, 0, -0.059))")
    L.append("polymer = grip | add(magbase)")
    L.append("polymer = polymer | smooth(angle=30) | " + DARK_MAT)
    return "\n".join(L) + "\n", 18.5


def rifle():
    L = ['units("m")']
    L.append("receiver = box(0.260, 0.036, 0.070, at=(0.070, 0, 0.070))")
    L.append("cover = box(0.200, 0.032, 0.022, at=(0.060, 0, 0.116))")
    L.append("barrel = " + cyl_x(0.0085, 0.430, 0.415, 0.092))
    L.append("gastube = " + cyl_x(0.0070, 0.200, 0.310, 0.122, 10))
    L.append("gasblock = box(0.030, 0.022, 0.050, at=(0.425, 0, 0.105))")
    L.append("muzzle = " + cyl_x(0.0115, 0.050, 0.645, 0.092))
    L.append("fsight = box(0.014, 0.012, 0.060, at=(0.590, 0, 0.128))")
    L.append("fsight2 = box(0.022, 0.020, 0.012, at=(0.590, 0, 0.160))")
    L.append("rsight = box(0.024, 0.022, 0.016, at=(0.185, 0, 0.137))")
    L.append("mag1 = box(0.052, 0.026, 0.100) | rot(0,10,0) | move(0.118, 0, -0.012)")
    L.append("mag2 = box(0.052, 0.026, 0.090) | rot(0,26,0) | move(0.145, 0, -0.088)")
    L.append("guard_b = box(0.075, 0.012, 0.005, at=(0.060, 0, 0.008))")
    L.append("guard_f = box(0.005, 0.012, 0.030, at=(0.097, 0, 0.022))")
    L.append("trigger = box(0.006, 0.006, 0.022, at=(0.055, 0, 0.022))")
    L.append("handle = box(0.022, 0.016, 0.010, at=(0.120, 0.024, 0.100))")
    parts = ["receiver", "cover", "barrel", "gastube", "gasblock", "muzzle", "fsight", "fsight2",
             "rsight", "mag1", "mag2", "guard_b", "guard_f", "trigger", "handle"]
    L.append("metal = " + union(parts))
    L.append("metal = metal | smooth(angle=30) | " + METAL_MAT)
    L.append("handguard = box(0.160, 0.042, 0.050, at=(0.300, 0, 0.085))")
    L.append("handguard2 = box(0.140, 0.034, 0.024, at=(0.300, 0, 0.122))")
    L.append("stock = " + profile_xz([(-0.060, 0.102), (-0.060, 0.040), (-0.300, 0.000),
                                      (-0.300, 0.088), (-0.230, 0.105)], 0.018))
    L.append("grip = " + profile_xz([(0.022, 0.036), (-0.020, 0.036), (-0.042, -0.068), (-0.002, -0.068)], 0.015))
    L.append("wood = handguard | add(handguard2) | add(stock) | add(grip)")
    L.append("wood = wood | smooth(angle=30) | " + WOOD_MAT)
    return "\n".join(L) + "\n", 67.0


def shotgun():
    L = ['units("m")']
    L.append("receiver = box(0.250, 0.040, 0.070, at=(0.075, 0, 0.070))")
    L.append("receiver = receiver | cut(box(0.075, 0.012, 0.026, at=(0.085, 0.020, 0.088)))")   # 抛壳口
    L.append("barrel = " + cyl_x(0.0125, 0.570, 0.485, 0.090))
    L.append("tube = " + cyl_x(0.0115, 0.470, 0.435, 0.055))
    L.append("band = box(0.016, 0.032, 0.066, at=(0.640, 0, 0.072))")
    L.append("bead = box(0.006, 0.006, 0.008, at=(0.760, 0, 0.106))")
    L.append("guard_b = box(0.075, 0.012, 0.005, at=(0.060, 0, 0.008))")
    L.append("guard_f = box(0.005, 0.012, 0.030, at=(0.097, 0, 0.022))")
    L.append("trigger = box(0.006, 0.006, 0.022, at=(0.055, 0, 0.022))")
    parts = ["receiver", "barrel", "tube", "band", "bead", "guard_b", "guard_f", "trigger"]
    L.append("metal = " + union(parts))
    L.append("metal = metal | smooth(angle=30) | " + METAL_MAT)
    L.append("pump = box(0.170, 0.046, 0.046, at=(0.360, 0, 0.052))")
    L.append("stock = " + profile_xz([(-0.050, 0.100), (-0.050, 0.040), (-0.310, 0.005),
                                      (-0.310, 0.095), (-0.220, 0.110)], 0.020))
    L.append("grip = " + profile_xz([(0.022, 0.036), (-0.022, 0.036), (-0.050, -0.062), (-0.012, -0.062)], 0.016))
    L.append("wood = pump | add(stock) | add(grip)")
    L.append("wood = wood | smooth(angle=30) | " + WOOD_MAT)
    return "\n".join(L) + "\n", 77.0


GUNS = [
    ("Pistol", pistol, ["metal", "polymer"]),
    ("Rifle", rifle, ["metal", "wood"]),
    ("Shotgun", shotgun, ["metal", "wood"]),
]


def privatize(text, keep):
    """把除 keep 之外的中间变量全部加 _ 前缀，避免 --scene 把它们也导出成网格。"""
    import re
    names = []
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("units("):
            continue
        lhs = s.split("=", 1)[0].strip()
        if lhs and lhs not in keep and lhs not in names:
            names.append(lhs)
    for n in sorted(names, key=len, reverse=True):
        text = re.sub(r"(?<![\w_])%s(?![\w])" % re.escape(n), "_" + n, text)
    return text


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    index = []
    for name, fn, parts in GUNS:
        src_text, muzzle = fn()
        src_text = privatize(src_text, set(parts))
        stem = "SM_OW_Gun_" + name
        src = os.path.join(OUT_DIR, stem + ".sculta")
        out = os.path.join(OUT_DIR, stem + ".glb")
        with open(src, "w", encoding="utf-8") as fh:
            fh.write(src_text)
        cmd = 'npx -y sculta-3d eval --scene --strict --unit m --out "%s" "%s"' % (out, src)
        p = subprocess.run(cmd, shell=True, capture_output=True, text=True, cwd=PROJ)
        ok = os.path.exists(out) and os.path.getsize(out) > 1000
        print("%s -> %s (%s)" % (stem, "OK" if ok else "FAIL",
                                 os.path.getsize(out) if os.path.exists(out) else 0))
        if not ok:
            print((p.stdout + p.stderr)[-800:])
            continue
        index.append({"name": stem, "parts": parts, "muzzle": muzzle})
    with open(os.path.join(OUT_DIR, "guns_index.json"), "w", encoding="utf-8") as fh:
        json.dump(index, fh, ensure_ascii=False, indent=1)
    print("生成 %d/%d -> %s" % (len(index), len(GUNS), OUT_DIR))


if __name__ == "__main__":
    main()
