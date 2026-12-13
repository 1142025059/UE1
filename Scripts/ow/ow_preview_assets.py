#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ow_preview_assets.py —— 批量出「展示版」渲染（带颜色的）

为什么需要这个脚本：
  工程用的 .sculta 材质是真 PBR（metallic 0.6~0.85）。Sculta 的渲染器是固定 studio 光照，
  没有环境贴图 —— 金属度一高就没有漫反射可体现，出来基本是一块黑铁/灰块。
  所以展示图必须单独配一套「美术色」：保留每个件的真实色相，把 metallic 降到 0.22。

  几何与工程版完全一致，工程版 GLB 的材质不动。这里只改临时副本。

用法（工程根目录）：
    python Scripts/ow/ow_preview_assets.py
产物：
    Scripts/ow/assets/out/<name>_hero.png    ← ISO 单角度大图，给展示用
    Scripts/ow/assets/out/<name>_view.png    ← 四视图，给质检用
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, "Scripts", "ow", "assets")
OUT = os.path.join(SRC, "out")
TMP = os.path.join(SRC, "_preview")

# 美术色：保留色相，亮度按 ~1.8 倍提，金属度压到 0.22
# 键是去掉 .sculta 的文件名；没列到的走默认中性灰
ART_TINT = {
    "SM_OW_Weapon_Crowbar":      (0.640, 0.610, 0.570),  # 旧钢
    "SM_OW_Weapon_FireAxe":      (0.660, 0.625, 0.585),  # 钢
    "SM_OW_Weapon_PipeSpear":    (0.620, 0.480, 0.360),  # 锈管
    "SM_OW_Weapon_SpikedClub":   (0.540, 0.360, 0.235),  # 旧木
    "SM_OW_Container_WoodCrate": (0.680, 0.510, 0.320),  # 松木
    "SM_OW_Container_AmmoBox":   (0.380, 0.430, 0.300),  # 军绿
    "SM_OW_Prop_OilDrum":        (0.280, 0.450, 0.580),  # 蓝桶
    "SM_OW_Barricade_Spike":     (0.600, 0.450, 0.350),  # 锈铁
    "SM_OW_Defense_Sandbag":     (0.680, 0.590, 0.430),  # 麻布
    "SM_OW_Prop_JerseyBarrier":  (0.740, 0.725, 0.705),  # 混凝土
    "SM_OW_Arch_WallWindow":     (0.660, 0.540, 0.450),  # 砖
    "SM_OW_Prop_Container":      (0.680, 0.370, 0.265),  # 锈红
    "SM_OW_Prop_StreetLamp":     (0.640, 0.650, 0.660),  # 镀锌
    "SM_OW_Prop_FireHydrant":    (0.740, 0.245, 0.195),  # 消防红
}
DEFAULT_TINT = (0.640, 0.615, 0.580)

MAT_RE = re.compile(r'mat\("[^"]*"\s*,\s*color=\([^)]*\)[^)]*\)')

# (view, 后缀, 像素, 是否同时导 GLB)
VIEWS = (
    ("iso", "hero", 900, True),
    ("quad", "view", 720, False),
)


def mat_line(base):
    r, g, b = ART_TINT.get(base, DEFAULT_TINT)
    return f'mat("M_Preview_Art", color=({r},{g},{b}), metallic=0.22, roughness=0.55)'


def main():
    os.makedirs(TMP, exist_ok=True)
    os.makedirs(OUT, exist_ok=True)

    scripts = sorted(f for f in os.listdir(SRC) if f.endswith(".sculta"))
    if not scripts:
        print("没有找到 .sculta 源脚本")
        return 1

    ok, fail = [], []
    for name in scripts:
        base = name[:-len(".sculta")]
        with open(os.path.join(SRC, name), "r", encoding="utf-8") as fh:
            text = fh.read()

        replacement = mat_line(base)
        new_text, n = MAT_RE.subn(lambda _m: replacement, text)
        if n == 0:
            print(f"[SKIP] {base}: 没有 mat(...) 行")
            fail.append(base)
            continue

        tmp_script = os.path.join(TMP, name)
        with open(tmp_script, "w", encoding="utf-8") as fh:
            fh.write(new_text)

        done = True
        for view, suffix, size, also_glb in VIEWS:
            png = os.path.join(OUT, f"{base}_{suffix}.png")
            cmd = [
                "npx", "-y", "sculta-3d", "eval",
                "--strict", "--unit", "m",
                "--view", view, "--size", str(size),
                "--render", png,
            ]
            if also_glb:
                cmd += ["--out", os.path.join(TMP, base + ".glb")]
            cmd.append(tmp_script)
            r = subprocess.run(cmd, capture_output=True, text=True, shell=True)
            if r.returncode != 0 or not os.path.exists(png):
                tail = (r.stderr or r.stdout or "").strip().splitlines()[-2:]
                print(f"[FAIL] {base} / {view}: {' / '.join(tail)}")
                done = False
                break

        if done:
            ok.append(base)
            print(f"[OK]   {base}")

    print(f"\n完成 {len(ok)} / {len(scripts)}（每件 2 张：hero + 四视图）")
    if fail:
        print("问题：" + ", ".join(fail))
    return 0 if len(ok) == len(scripts) else 1


if __name__ == "__main__":
    sys.exit(main())
