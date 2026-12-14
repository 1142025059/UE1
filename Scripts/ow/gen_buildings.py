# -*- coding: utf-8 -*-
"""按关卡里现有方块楼的尺寸，批量生成带真实几何的建筑 GLB（Sculta 建模）。

每栋楼导出 3 个 part（同一个 GLB 里 3 个 mesh）：
  Body  —— 墙体（窗洞/门洞切穿）+ 勒脚 + 女儿墙 + 屋顶楼梯间/空调/水箱
  Trim  —— 窗台/窗楣/门扇/雨棚/楼层线脚
  Glass —— 窗洞底的玻璃

用法：python Scripts/ow/gen_buildings.py [buildings.json]
产物：Scripts/ow/assets/bldg/SM_OW_Bldg_<idx>.glb + bldg_index.json
"""
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(os.path.dirname(HERE))
OUT_DIR = os.path.join(HERE, "assets", "bldg")
SRC_JSON = sys.argv[1] if len(sys.argv) > 1 else r"D:\_workspace\_scratch\buildings.json"

STYLES = {
    # bay: 开间宽；ww/wh: 窗洞宽高；sill: 窗台距楼板；ledge: 是否每层一圈线脚
    "A": {"bay": 4.0, "ww": 2.0, "wh": 1.6, "sill": 1.0, "ledge": False, "mat": "brick"},
    "B": {"bay": 3.2, "ww": 2.4, "wh": 1.5, "sill": 1.0, "ledge": True, "mat": "concrete"},
    "C": {"bay": 5.0, "ww": 2.6, "wh": 1.1, "sill": 2.0, "ledge": False, "mat": "metal"},
    "D": {"bay": 3.6, "ww": 1.8, "wh": 2.2, "sill": 0.7, "ledge": False, "mat": "plaster"},
}


def det(s):
    h = 2166136261
    for ch in s:
        h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
    return h


def fmt(v):
    return ("%.3f" % v).rstrip("0").rstrip(".") if abs(v) >= 1e-6 else "0"


def gen_script(idx, W, D, H, style_key, seed):
    st = STYLES[style_key]
    floors = max(2, int(round(H / 3.6)))
    fh = H / floors
    margin = 0.8
    nx = max(1, int((W - 2 * margin) / st["bay"]))
    ny = max(1, int((D - 2 * margin) / st["bay"]))
    sx = (W - 2 * margin) / nx
    sy = (D - 2 * margin) / ny
    ww = min(st["ww"], sx - 0.8, sy - 0.8)
    wh = min(st["wh"], fh - st["sill"] - 0.5)
    x0 = -W / 2 + margin + sx / 2
    y0 = -D / 2 + margin + sy / 2
    z0 = fh + st["sill"] + wh / 2          # 二层起才有标准窗
    nfl = floors - 1
    door_x = -W / 4 if W >= 12 else 0.0
    shop_w = max(1.6, W / 2 - 2.2)

    L = []
    L.append("# SM_OW_Bldg_%03d —— %s 风格 %.1f x %.1f x %.1f m" % (idx, style_key, W, D, H))
    L.append("units(\"m\")")
    L.append("body = box(%s, %s, %s, at=(0, 0, %s))" % (fmt(W), fmt(D), fmt(H), fmt(H / 2)))
    # 勒脚
    L.append("body = body | add(box(%s, %s, 0.55, at=(0, 0, 0.275)))" % (fmt(W + 0.16), fmt(D + 0.16)))

    if nfl > 0:
        # 前后立面窗
        L.append("_wf = box(%s, 0.5, %s, at=(%s, %s, %s)) | array(%d, (%s, 0, 0)) | array(%d, (0, 0, %s))" % (
            fmt(ww), fmt(wh), fmt(x0), fmt(-D / 2), fmt(z0), nx, fmt(sx), nfl, fmt(fh)))
        L.append("_wb = box(%s, 0.5, %s, at=(%s, %s, %s)) | array(%d, (%s, 0, 0)) | array(%d, (0, 0, %s))" % (
            fmt(ww), fmt(wh), fmt(x0), fmt(D / 2), fmt(z0), nx, fmt(sx), nfl, fmt(fh)))
        # 左右立面窗
        L.append("_wl = box(0.5, %s, %s, at=(%s, %s, %s)) | array(%d, (0, %s, 0)) | array(%d, (0, 0, %s))" % (
            fmt(ww), fmt(wh), fmt(-W / 2), fmt(y0), fmt(z0), ny, fmt(sy), nfl, fmt(fh)))
        L.append("_wr = box(0.5, %s, %s, at=(%s, %s, %s)) | array(%d, (0, %s, 0)) | array(%d, (0, 0, %s))" % (
            fmt(ww), fmt(wh), fmt(W / 2), fmt(y0), fmt(z0), ny, fmt(sy), nfl, fmt(fh)))
        L.append("body = body | cut(_wf) | cut(_wb) | cut(_wl) | cut(_wr)")

    # 底层：门洞 + 店面橱窗
    L.append("body = body | cut(box(1.5, 0.5, 2.45, at=(%s, %s, 1.225)))" % (fmt(door_x), fmt(-D / 2)))
    if W >= 12:
        L.append("body = body | cut(box(%s, 0.5, 2.2, at=(%s, %s, 1.65)))" % (
            fmt(shop_w), fmt(W / 4), fmt(-D / 2)))

    # 女儿墙（四面，略微内收避免共面）
    pt = 0.28
    ph = 1.0
    L.append("body = body | add(box(%s, %s, %s, at=(0, %s, %s)))" % (
        fmt(W - 0.02), fmt(pt), fmt(ph), fmt(-D / 2 + pt / 2 + 0.01), fmt(H + ph / 2 - 0.02)))
    L.append("body = body | add(box(%s, %s, %s, at=(0, %s, %s)))" % (
        fmt(W - 0.02), fmt(pt), fmt(ph), fmt(D / 2 - pt / 2 - 0.01), fmt(H + ph / 2 - 0.02)))
    L.append("body = body | add(box(%s, %s, %s, at=(%s, 0, %s)))" % (
        fmt(pt), fmt(D - 0.02), fmt(ph), fmt(-W / 2 + pt / 2 + 0.01), fmt(H + ph / 2 - 0.02)))
    L.append("body = body | add(box(%s, %s, %s, at=(%s, 0, %s)))" % (
        fmt(pt), fmt(D - 0.02), fmt(ph), fmt(W / 2 - pt / 2 - 0.01), fmt(H + ph / 2 - 0.02)))

    # 屋顶：楼梯间 + 空调 + 水箱
    bx = W * 0.22
    by = D * 0.18
    L.append("body = body | add(box(3.2, 3.0, 2.7, at=(%s, %s, %s)))" % (fmt(bx), fmt(by), fmt(H + 1.30)))
    L.append("body = body | cut(box(1.1, 0.4, 2.1, at=(%s, %s, %s)))" % (
        fmt(bx), fmt(by - 1.5), fmt(H + 1.02)))
    nac = 1 + seed % 3
    for k in range(nac):
        ax = -W * 0.28 + k * 2.2
        ay = -D * 0.25 + (seed >> (k * 2)) % 3 * 1.6
        L.append("body = body | add(box(1.7, 1.1, 1.05, at=(%s, %s, %s)))" % (
            fmt(ax), fmt(ay), fmt(H + 0.48)))
    if seed % 3 == 0:
        tx = -W * 0.22
        ty = D * 0.24
        for lx, ly in ((-0.8, -0.8), (0.8, -0.8), (-0.8, 0.8), (0.8, 0.8)):
            L.append("body = body | add(box(0.16, 0.16, 1.3, at=(%s, %s, %s)))" % (
                fmt(tx + lx), fmt(ty + ly), fmt(H + 0.62)))
        L.append("body = body | add(cyl(1.25, 2.2, segs=16, at=(%s, %s, %s)))" % (
            fmt(tx), fmt(ty), fmt(H + 1.25 + 1.1)))
    L.append("body = body | smooth(angle=30)")
    L.append("body = body | mat(\"M_OW_BldgBody\", color=(0.32,0.30,0.28), metallic=0.0, roughness=0.9)")

    # ---------- Trim ----------
    T = []
    if nfl > 0:
        sill_z = z0 - wh / 2 - 0.05
        lint_z = z0 + wh / 2 + 0.05
        T.append("tf = box(%s, 0.16, 0.10, at=(%s, %s, %s)) | array(%d, (%s, 0, 0)) | array(%d, (0, 0, %s))" % (
            fmt(ww + 0.34), fmt(x0), fmt(-D / 2 - 0.02), fmt(sill_z), nx, fmt(sx), nfl, fmt(fh)))
        T.append("tb = box(%s, 0.16, 0.10, at=(%s, %s, %s)) | array(%d, (%s, 0, 0)) | array(%d, (0, 0, %s))" % (
            fmt(ww + 0.34), fmt(x0), fmt(D / 2 + 0.02), fmt(sill_z), nx, fmt(sx), nfl, fmt(fh)))
        T.append("tl = box(0.16, %s, 0.10, at=(%s, %s, %s)) | array(%d, (0, %s, 0)) | array(%d, (0, 0, %s))" % (
            fmt(ww + 0.34), fmt(-W / 2 - 0.02), fmt(y0), fmt(sill_z), ny, fmt(sy), nfl, fmt(fh)))
        T.append("tr = box(0.16, %s, 0.10, at=(%s, %s, %s)) | array(%d, (0, %s, 0)) | array(%d, (0, 0, %s))" % (
            fmt(ww + 0.34), fmt(W / 2 + 0.02), fmt(y0), fmt(sill_z), ny, fmt(sy), nfl, fmt(fh)))
        T.append("lf = box(%s, 0.14, 0.12, at=(%s, %s, %s)) | array(%d, (%s, 0, 0)) | array(%d, (0, 0, %s))" % (
            fmt(ww + 0.34), fmt(x0), fmt(-D / 2 - 0.01), fmt(lint_z), nx, fmt(sx), nfl, fmt(fh)))
        T.append("lb = box(%s, 0.14, 0.12, at=(%s, %s, %s)) | array(%d, (%s, 0, 0)) | array(%d, (0, 0, %s))" % (
            fmt(ww + 0.34), fmt(x0), fmt(D / 2 + 0.01), fmt(lint_z), nx, fmt(sx), nfl, fmt(fh)))
        T.append("ll = box(0.14, %s, 0.12, at=(%s, %s, %s)) | array(%d, (0, %s, 0)) | array(%d, (0, 0, %s))" % (
            fmt(ww + 0.34), fmt(-W / 2 - 0.01), fmt(y0), fmt(lint_z), ny, fmt(sy), nfl, fmt(fh)))
        T.append("lr = box(0.14, %s, 0.12, at=(%s, %s, %s)) | array(%d, (0, %s, 0)) | array(%d, (0, 0, %s))" % (
            fmt(ww + 0.34), fmt(W / 2 + 0.01), fmt(y0), fmt(lint_z), ny, fmt(sy), nfl, fmt(fh)))
    if st["ledge"]:
        for f in range(1, floors):
            zz = f * fh
            T.append("ledge = box(%s, %s, 0.16, at=(0, 0, %s)) | cut(box(%s, %s, 0.4, at=(0, 0, %s)))" % (
                fmt(W + 0.24), fmt(D + 0.24), fmt(zz), fmt(W - 0.1), fmt(D - 0.1), fmt(zz)))
    # 门扇 + 雨棚 + 店面卷帘
    T.append("door = box(1.4, 0.07, 2.35, at=(%s, %s, 1.175))" % (fmt(door_x), fmt(-D / 2 + 0.19)))
    T.append("canopy = box(2.7, 1.1, 0.12, at=(%s, %s, 2.62))" % (fmt(door_x), fmt(-D / 2 - 0.5)))
    if W >= 12:
        T.append("shutter = box(%s, 0.07, 2.1, at=(%s, %s, 1.65))" % (
            fmt(shop_w - 0.1), fmt(W / 4), fmt(-D / 2 + 0.19)))
    body_trim = None
    # 逐条 add 进同一个 part（多个互不相连的壳是允许的，导出时是一个 mesh）
    L.append("trim = box(0.2, 0.2, 0.2, at=(0, 0, 0.1))")
    for t in T:
        name = "_" + t.split(" = ")[0]
        L.append("_" + t)
        L.append("trim = trim | add(%s)" % name)
    L.append("trim = trim | mat(\"M_OW_BldgTrim\", color=(0.55,0.55,0.52), metallic=0.0, roughness=0.7)")

    # ---------- Glass ----------
    G = []
    if nfl > 0:
        G.append("gf = box(%s, 0.05, %s, at=(%s, %s, %s)) | array(%d, (%s, 0, 0)) | array(%d, (0, 0, %s))" % (
            fmt(ww - 0.04), fmt(wh - 0.04), fmt(x0), fmt(-D / 2 + 0.21), fmt(z0), nx, fmt(sx), nfl, fmt(fh)))
        G.append("gb = box(%s, 0.05, %s, at=(%s, %s, %s)) | array(%d, (%s, 0, 0)) | array(%d, (0, 0, %s))" % (
            fmt(ww - 0.04), fmt(wh - 0.04), fmt(x0), fmt(D / 2 - 0.21), fmt(z0), nx, fmt(sx), nfl, fmt(fh)))
        G.append("gl = box(0.05, %s, %s, at=(%s, %s, %s)) | array(%d, (0, %s, 0)) | array(%d, (0, 0, %s))" % (
            fmt(ww - 0.04), fmt(wh - 0.04), fmt(-W / 2 + 0.21), fmt(y0), fmt(z0), ny, fmt(sy), nfl, fmt(fh)))
        G.append("gr = box(0.05, %s, %s, at=(%s, %s, %s)) | array(%d, (0, %s, 0)) | array(%d, (0, 0, %s))" % (
            fmt(ww - 0.04), fmt(wh - 0.04), fmt(W / 2 - 0.21), fmt(y0), fmt(z0), ny, fmt(sy), nfl, fmt(fh)))
    if W >= 12:
        G.append("gs = box(%s, 0.05, 2.1, at=(%s, %s, 1.65))" % (
            fmt(shop_w - 0.04), fmt(W / 4), fmt(-D / 2 + 0.21)))
    L.append("glass = box(0.2, 0.2, 0.2, at=(0, 0, 0.1))")
    for g in G:
        name = "_" + g.split(" = ")[0]
        L.append("_" + g)
        L.append("glass = glass | add(%s)" % name)
    L.append("glass = glass | mat(\"M_OW_BldgGlass\", color=(0.02,0.03,0.05), metallic=0.6, roughness=0.12)")
    return "\n".join(L) + "\n"


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(SRC_JSON, "r", encoding="utf-8") as f:
        rows = json.load(f)
    index = []
    keys = list(STYLES.keys())
    for i, r in enumerate(rows):
        W = r["w"] / 100.0
        D = r["d"] / 100.0
        H = r["h"] / 100.0
        seed = det(r["label"])
        style = keys[seed % len(keys)]
        if H < 11.0:
            style = "C"          # 矮楼当仓库
        name = "SM_OW_Bldg_%03d" % i
        src = os.path.join(OUT_DIR, name + ".sculta")
        with open(src, "w", encoding="utf-8") as f:
            f.write(gen_script(i, W, D, H, style, seed))
        out = os.path.join(OUT_DIR, name + ".glb")
        cmd = 'npx -y sculta-3d eval --scene --strict --unit m --out "%s" "%s"' % (out, src)
        p = subprocess.run(cmd, shell=True, capture_output=True, text=True, cwd=PROJ)
        ok = os.path.exists(out) and os.path.getsize(out) > 1000
        if not ok:
            print("FAIL %s: %s" % (name, (p.stdout + p.stderr)[-400:]))
            continue
        index.append({"idx": i, "name": name, "label": r["label"], "style": style,
                      "x": r["x"], "y": r["y"], "yaw": r["yaw"],
                      "w": r["w"], "d": r["d"], "h": r["h"]})
        if i % 10 == 0:
            print("... %d/%d" % (i + 1, len(rows)))
    with open(os.path.join(OUT_DIR, "bldg_index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1)
    print("生成 %d/%d -> %s" % (len(index), len(rows), OUT_DIR))


if __name__ == "__main__":
    main()
