#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OW 世界布局生成器 —— 纯标准库，不需要 UE，直接跑。

作用：
  把 OW_Districts.csv / OW_Landmarks.csv 里的"距离、环、评分"变成
  关卡里的真实世界坐标（单位 uu，1 m = 100 uu）。
  产出 Docs/DataTables/OW_WorldLayout.csv，编辑器内的 ow_worldgen.py 读它来 spawn。

坐标规则（与 Docs/04 第 3 节的环形图一致）：
  - 原点 = R04 梧桐里住宅区中心（也是出生点）
  - 每个区一个方位角 + Docs 里的"距起点"
  - 区内 27 个地标用黄金角螺旋确定性散布，半径 ≤ 240 m，永不重叠（最小间距约 55 m）
  - B00 地下管网整体下沉 8 m（Z = -800），入口落在 C02 边缘

用法：
  python Scripts/ow/ow_world_layout.py            # 生成 CSV
  python Scripts/ow/ow_world_layout.py --print    # 顺便打印到终端

归属：@A（世界层）｜只读 OW_ 表，只写 OW_WorldLayout.csv，不碰 @B 任何东西
"""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TABLE_DIR = ROOT / "Docs" / "DataTables"

# 区中心：方位角（度，0=正北，顺时针）、离原点距离（米，优先用 CSV 的 DistanceM）
ZONE_ANGLE_DEG = {
    "R04": 250.0,   # 住宅区：西南，起点
    "C02": 285.0,   # 商业街：正南偏西
    "B00": 285.0,   # 地下管网：贴 C02，整体下沉
    "I03": 195.0,   # 工业区：正西偏南
    "H01": 105.0,   # 医院：正东偏南
    "W05": 55.0,    # 水厂：东北
    "F07": 325.0,   # 黑松林：西北
    "M09": 80.0,    # 检查站：正北偏东，最远
}

# 区半径（米）：单区约 600x600，半宽 300；地标散布用 240 留边
ZONE_HALF_M = 300.0
LANDMARK_SPREAD_M = 240.0
GOLDEN_DEG = 137.507764

# 特殊：整体下沉（米）
ZONE_Z_OFFSET_M = {"B00": -8.0}

UU_PER_M = 100.0


def read_csv(path: Path) -> list[dict[str, str]]:
    raw = path.read_text(encoding="utf-8-sig").splitlines()
    rows = list(csv.reader(raw))
    header, body = rows[0], rows[2:]
    return [dict(zip(header, r)) for r in body if any(c.strip() for c in r)]


def polar(dist_m: float, angle_deg: float) -> tuple[float, float]:
    """方位角 0=正北，顺时针。返回 (x, y)，UE 里 X 向前=北，Y 向右=东。"""
    rad = math.radians(angle_deg)
    return dist_m * math.cos(rad), dist_m * math.sin(rad)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--print", dest="do_print", action="store_true")
    ap.add_argument("--out", default=str(TABLE_DIR / "OW_WorldLayout.csv"))
    args = ap.parse_args()

    districts = read_csv(TABLE_DIR / "OW_Districts.csv")
    landmarks = read_csv(TABLE_DIR / "OW_Landmarks.csv")

    if not districts or not landmarks:
        print("读表失败")
        return 2

    out: list[dict[str, object]] = []

    # ---- 区中心 ----
    centers: dict[str, tuple[float, float, float]] = {}
    for d in districts:
        did = d["RowId"].strip()
        dist_m = float(d["DistanceM"])
        # R04 是原点：距离写 600 但它是起点，压到 0
        if did == "R04":
            dist_m = 0.0
        x, y = polar(dist_m, ZONE_ANGLE_DEG.get(did, 0.0))
        z = ZONE_Z_OFFSET_M.get(did, 0.0) * UU_PER_M
        centers[did] = (x * UU_PER_M, y * UU_PER_M, z)

        out.append({
            "RowId": f"ZONE_{did}",
            "DistrictId": did,
            "DisplayName": d["DisplayName"],
            "Kind": "DistrictCenter",
            "WorldX": round(x * UU_PER_M, 1),
            "WorldY": round(y * UU_PER_M, 1),
            "WorldZ": round(z, 1),
            "RotationYaw": 0.0,
            "CanShelter": "",
            "DefenseScore": "",
            "ZoneHalfM": ZONE_HALF_M,
            "ActorTag": f"OW.District.{did}",
        })

    # ---- 地标 ----
    by_district: dict[str, list[dict[str, str]]] = {}
    for lm in landmarks:
        by_district.setdefault(lm["DistrictId"].strip(), []).append(lm)

    min_gap = 1e9
    placed: list[tuple[float, float]] = []

    for did, items in by_district.items():
        if did not in centers:
            print(f"WARN 地标引用了不存在的区 {did}，跳过 {len(items)} 个")
            continue
        cx, cy, cz = centers[did]
        n = len(items)
        # 半径按 sqrt(i/n) 从内到外，保证间距均匀
        for i, lm in enumerate(items):
            ang = math.radians(i * GOLDEN_DEG)
            r = LANDMARK_SPREAD_M * math.sqrt((i + 1) / max(n, 1)) * UU_PER_M
            x = cx + r * math.cos(ang)
            y = cy + r * math.sin(ang)
            # 同一区的间距检查
            for (px, py) in placed:
                gap = math.hypot(x - px, y - py) / UU_PER_M
                min_gap = min(min_gap, gap)
            placed.append((x, y))

            out.append({
                "RowId": lm["RowId"],
                "DistrictId": did,
                "DisplayName": lm["DisplayName"],
                "Kind": lm["Kind"],
                "WorldX": round(x, 1),
                "WorldY": round(y, 1),
                "WorldZ": round(cz, 1),
                "RotationYaw": round((i * GOLDEN_DEG) % 360.0, 1),
                "CanShelter": lm["bCanShelter"],
                "DefenseScore": lm["DefenseScore"],
                "ZoneHalfM": "",
                "ActorTag": f"OW.Landmark.{lm['RowId']}"
                            + (".Shelter" if lm["bCanShelter"].strip().lower() == "true" else ""),
            })

    # ---- 写盘 ----
    cols = ["RowId", "DistrictId", "DisplayName", "Kind", "WorldX", "WorldY", "WorldZ",
            "RotationYaw", "CanShelter", "DefenseScore", "ZoneHalfM", "ActorTag"]
    out_path = Path(args.out)
    with out_path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        for r in out:
            w.writerow({c: r.get(c, "") for c in cols})

    shelters = sum(1 for r in out if str(r.get("CanShelter", "")).lower() == "true")
    print(f"已生成 {out_path}")
    print(f"  区域 {len(districts)} / 地标 {len(landmarks)} / 可过夜地标 {shelters}")
    print(f"  地标最小间距 {min_gap:.1f} m（<40 m 就要调 LANDMARK_SPREAD_M）")
    xs = [float(r["WorldX"]) for r in out]
    ys = [float(r["WorldY"]) for r in out]
    print(f"  世界包围盒 X {min(xs)/100:.0f}..{max(xs)/100:.0f} m, "
          f"Y {min(ys)/100:.0f}..{max(ys)/100:.0f} m")

    if args.do_print:
        for r in out:
            print(f"  {r['RowId']:<22} {r['DistrictId']:<4} "
                  f"({float(r['WorldX'])/100:8.1f}, {float(r['WorldY'])/100:8.1f}) m  "
                  f"{r['ActorTag']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
