#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ow_glb_stats.py —— 直接从 GLB 二进制里读几何统计

ow_preview_assets.py 抓 eval 的 stdout 会抓错行（输出按字母序排，最后一行不见得是合并体）。
GLB 里存的是最终导出的真实几何，读它才准。

用法（工程根目录）：
    python Scripts/ow/ow_glb_stats.py
产物：
    Scripts/ow/assets/out/asset_stats.json
"""
import json
import os
import struct
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "Scripts", "ow", "assets", "out")


def read_glb(path):
    with open(path, "rb") as fh:
        data = fh.read()
    magic, version, total = struct.unpack("<III", data[:12])
    if magic != 0x46546C67:  # 'glTF'
        raise ValueError(f"{path} 不是 GLB")
    off = 12
    gltf = None
    while off < total:
        clen, ctype = struct.unpack("<II", data[off:off + 8])
        chunk = data[off + 8: off + 8 + clen]
        if ctype == 0x4E4F534A:  # JSON
            gltf = json.loads(chunk.decode("utf-8"))
            break
        off += 8 + clen
    if gltf is None:
        raise ValueError(f"{path} 没有 JSON chunk")

    verts = tris = 0
    lo = [float("inf")] * 3
    hi = [float("-inf")] * 3
    accs = gltf.get("accessors", [])
    for mesh in gltf.get("meshes", []):
        for prim in mesh.get("primitives", []):
            pa = prim.get("attributes", {}).get("POSITION")
            if pa is not None and pa < len(accs):
                a = accs[pa]
                verts += int(a.get("count", 0))
                amin, amax = a.get("min"), a.get("max")
                if amin and amax:
                    for i in range(3):
                        lo[i] = min(lo[i], float(amin[i]))
                        hi[i] = max(hi[i], float(amax[i]))
            ia = prim.get("indices")
            if ia is not None and ia < len(accs):
                tris += int(accs[ia].get("count", 0)) // 3

    size = [round(hi[i] - lo[i], 3) if hi[i] > lo[i] else 0.0 for i in range(3)]
    return {
        "verts": verts,
        "tris": tris,
        "size": size,
        "min": [round(v, 3) for v in lo],
        "max": [round(v, 3) for v in hi],
        "glb_kb": round(os.path.getsize(path) / 1024, 1),
        "materials": [m.get("name", "") for m in gltf.get("materials", [])],
        "meshes": len(gltf.get("meshes", [])),
    }


def main():
    if not os.path.isdir(OUT):
        print("没有 out 目录")
        return 1
    stats = {}
    for name in sorted(os.listdir(OUT)):
        if not name.endswith(".glb"):
            continue
        base = name[:-4]
        try:
            stats[base] = read_glb(os.path.join(OUT, name))
        except Exception as exc:  # noqa: BLE001
            print(f"[FAIL] {base}: {exc}")

    with open(os.path.join(OUT, "asset_stats.json"), "w", encoding="utf-8") as fh:
        json.dump(stats, fh, ensure_ascii=False, indent=2)

    print(f"{'asset':38} {'V':>6} {'F':>6} {'KB':>7}  size (m)")
    for base, s in stats.items():
        dims = " x ".join(f"{v:g}" for v in s["size"])
        print(f"{base:38} {s['verts']:>6} {s['tris']:>6} {s['glb_kb']:>7}  {dims}")
    print(f"\n共 {len(stats)} 件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
