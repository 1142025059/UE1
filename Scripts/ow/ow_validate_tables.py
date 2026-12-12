#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OW 数据表校验器 —— 不需要 UE 编辑器，用系统 Python 直接跑。

设计意图：
  UE 的 CSV -> DataTable 导入会在类型行不匹配时静默丢列或整表失败，
  而且报错只有一行 "Import failed"。两个人协作时这种错最难查。
  所以在导入之前，先用这个脚本把表扫一遍。

用法：
  python Scripts/ow/ow_validate_tables.py
  python Scripts/ow/ow_validate_tables.py --strict   # 有任何 WARN 也返回非 0

归属：@A（世界层）｜只校验 OW_ 前缀的表，不碰 @B 的四张表
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

# UE 支持的 CSV 类型行记号
VALID_TYPES = {"Name", "String", "Int32", "Int64", "Float", "Bool", "Text"}

# 每张表的列 schema：(列名, UE 类型, 是否必填)
SCHEMAS: dict[str, list[tuple[str, str, bool]]] = {
    "OW_Districts.csv": [
        ("RowId", "Name", True),
        ("DisplayName", "String", True),
        ("Ring", "Name", True),
        ("DistanceM", "Int32", True),
        ("RiskLevel", "Int32", True),
        ("ThreatBase", "Float", True),
        ("LootTier", "Int32", True),
        ("PrimaryLootTag", "Name", False),
        ("TravelSec", "Float", True),
        ("bShelterCandidate", "Bool", True),
        ("FlavorText", "String", False),
    ],
    "OW_Landmarks.csv": [
        ("RowId", "Name", True),
        ("DisplayName", "String", True),
        ("Kind", "Name", True),
        ("DistrictId", "Name", True),
        ("Entrances", "Int32", True),
        ("ReinforceableWalls", "Int32", True),
        ("Sightlines", "Int32", True),
        ("bWaterWithin200m", "Bool", True),
        ("ExitRoutes", "Int32", True),
        ("LootWithin300m", "Int32", True),
        ("DefenseScore", "Float", True),
        ("bCanShelter", "Bool", True),
    ],
    "OW_Tides.csv": [
        ("RowId", "Name", True),
        ("TriggerDay", "Int32", True),
        ("DistrictCount", "Int32", True),
        ("ThreatMultiplier", "Float", True),
        ("DurationNights", "Int32", True),
        ("ResourceBonus", "Float", True),
    ],
    "OW_Events.csv": [
        ("RowId", "Name", True),
        ("DisplayName", "String", True),
        ("Chance", "Float", True),
        ("Condition", "Name", True),
        ("ChoiceA", "String", True),
        ("ChoiceB", "String", True),
        ("ChoiceATag", "Name", False),
        ("ChoiceBTag", "Name", False),
    ],
    "OW_Weather.csv": [
        ("RowId", "Name", True),
        ("DisplayName", "String", True),
        ("VisibilityScale", "Float", True),
        ("NoiseScale", "Float", True),
        ("TempDeltaC", "Float", True),
        ("Weight", "Float", True),
        ("EffectTag", "Name", False),
    ],
}

VALID_RINGS = {"Near", "Mid", "Far", "Extreme"}

# 与 Docs/04_开放世界设计.md 第 5.2 节保持一致；改公式必须两处一起改
def shelter_score(entrances: int, walls: int, sightlines: int,
                  water: bool, exits: int, loot: int) -> float:
    return (
        25.0 * (1.0 - min(entrances, 4) / 4.0)
        + 20.0 * (min(walls, 4) / 4.0)
        + 15.0 * (1.0 - min(sightlines, 5) / 5.0)
        + 15.0 * (1.0 if water else 0.4)
        + 15.0 * (1.0 if exits >= 2 else 0.3)
        + 10.0 * (min(loot, 3) / 3.0)
    )


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warns: list[str] = []
        self.lines: list[str] = []

    def err(self, msg: str) -> None:
        self.errors.append(msg)
        self.lines.append(f"  [ERR ] {msg}")

    def warn(self, msg: str) -> None:
        self.warns.append(msg)
        self.lines.append(f"  [WARN] {msg}")

    def ok(self, msg: str) -> None:
        self.lines.append(f"  [ OK ] {msg}")

    def head(self, msg: str) -> None:
        self.lines.append(f"\n== {msg} ==")


def read_table(path: Path, rep: Report) -> list[dict[str, str]] | None:
    """读 CSV，返回 dict 行列表。第一行=列名，第二行=UE 类型行。"""
    raw = path.read_text(encoding="utf-8-sig").splitlines()
    if len(raw) < 2:
        rep.err(f"{path.name}: 不足 2 行（列名行 + 类型行）")
        return None

    reader = list(csv.reader(raw))
    header, types = reader[0], reader[1]
    body = reader[2:]

    if len(header) != len(types):
        rep.err(f"{path.name}: 列名 {len(header)} 列，类型行 {len(types)} 列，不匹配")
        return None

    bad_types = [f"{h}={t}" for h, t in zip(header, types) if t not in VALID_TYPES]
    if bad_types:
        rep.err(f"{path.name}: 非法类型记号 {bad_types}")

    rows: list[dict[str, str]] = []
    for i, cells in enumerate(body, start=3):
        if not any(c.strip() for c in cells):
            continue
        if len(cells) != len(header):
            rep.err(f"{path.name} 第 {i} 行: {len(cells)} 列，期望 {len(header)} 列")
            continue
        rows.append(dict(zip(header, cells)))

    rep.ok(f"{path.name}: {len(rows)} 行 × {len(header)} 列")
    return rows


def check_schema(name: str, header: list[str], rep: Report) -> None:
    expect = SCHEMAS[name]
    exp_names = [c[0] for c in expect]
    if header == exp_names:
        rep.ok(f"{name}: 列顺序与 schema 一致")
        return
    missing = [n for n in exp_names if n not in header]
    extra = [n for n in header if n not in exp_names]
    if missing:
        rep.err(f"{name}: 缺少列 {missing}")
    if extra:
        rep.warn(f"{name}: 多出列 {extra}（schema 未登记，导入会忽略）")
    if not missing and not extra:
        rep.warn(f"{name}: 列齐全但顺序与 schema 不同")


def to_int(row: dict[str, str], col: str, name: str, rep: Report) -> int | None:
    v = row.get(col, "").strip()
    try:
        return int(v)
    except ValueError:
        rep.err(f"{name} / {row.get('RowId','?')}: {col}='{v}' 不是整数")
        return None


def to_float(row: dict[str, str], col: str, name: str, rep: Report) -> float | None:
    v = row.get(col, "").strip()
    try:
        return float(v)
    except ValueError:
        rep.err(f"{name} / {row.get('RowId','?')}: {col}='{v}' 不是数字")
        return None


def to_bool(row: dict[str, str], col: str, name: str, rep: Report) -> bool | None:
    v = row.get(col, "").strip().lower()
    if v in ("true", "1", "yes"):
        return True
    if v in ("false", "0", "no"):
        return False
    rep.err(f"{name} / {row.get('RowId','?')}: {col}='{v}' 不是 Bool（要 True/False）")
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true", help="有 WARN 也失败")
    ap.add_argument("--dir", default=None, help="数据表目录，默认自动定位 Docs/DataTables")
    args = ap.parse_args()

    if args.dir:
        table_dir = Path(args.dir)
    else:
        table_dir = Path(__file__).resolve().parents[2] / "Docs" / "DataTables"

    rep = Report()
    rep.head(f"OW 数据表校验 · {table_dir}")

    if not table_dir.is_dir():
        print(f"找不到目录: {table_dir}")
        return 2

    tables: dict[str, list[dict[str, str]]] = {}
    headers: dict[str, list[str]] = {}

    for fname in SCHEMAS:
        path = table_dir / fname
        if not path.exists():
            rep.err(f"{fname}: 文件不存在")
            continue
        rows = read_table(path, rep)
        if rows is None:
            continue
        with path.open(encoding="utf-8-sig") as fh:
            header = next(csv.reader(fh))
        check_schema(fname, header, rep)

        # RowId 唯一性 + Name 合法性（UE 行名不能含空格/逗号/特殊符号）
        seen: set[str] = set()
        for r in rows:
            rid = r.get("RowId", "").strip()
            if not rid:
                rep.err(f"{fname}: 存在空 RowId")
                continue
            if rid in seen:
                rep.err(f"{fname}: RowId 重复 '{rid}'")
            seen.add(rid)
            if not re.fullmatch(r"[A-Za-z0-9_]+", rid):
                rep.err(f"{fname}: RowId '{rid}' 含非法字符（只能 A-Z a-z 0-9 _）")

        tables[fname] = rows
        headers[fname] = header

    # ---- Districts 枚举值检查 ----
    rep.head("枚举与取值")
    districts = tables.get("OW_Districts.csv", [])
    for r in districts:
        ring = r.get("Ring", "").strip()
        if ring not in VALID_RINGS:
            rep.err(f"OW_Districts / {r['RowId']}: Ring='{ring}' 不在 {sorted(VALID_RINGS)}")
        lvl = to_int(r, "RiskLevel", "OW_Districts", rep)
        if lvl is not None and not (1 <= lvl <= 5):
            rep.err(f"OW_Districts / {r['RowId']}: RiskLevel={lvl} 超出 1-5")
        tb = to_float(r, "ThreatBase", "OW_Districts", rep)
        if tb is not None and not (0.5 <= tb <= 3.0):
            rep.warn(f"OW_Districts / {r['RowId']}: ThreatBase={tb} 超出常见区间 0.5-3.0")
        to_bool(r, "bShelterCandidate", "OW_Districts", rep)

    weather = tables.get("OW_Weather.csv", [])
    total_w = 0.0
    for r in weather:
        w = to_float(r, "Weight", "OW_Weather", rep)
        if w is not None:
            total_w += w
        vis = to_float(r, "VisibilityScale", "OW_Weather", rep)
        if vis is not None and not (0.0 < vis <= 1.5):
            rep.warn(f"OW_Weather / {r['RowId']}: VisibilityScale={vis} 超出 0-1.5")
    if total_w and abs(total_w - 100.0) > 0.01:
        rep.warn(f"OW_Weather: Weight 合计 {total_w}，不是 100（若是相对权重可忽略）")

    # ---- Landmarks 引用完整性 + 评分复算 + 可过夜覆盖 ----
    rep.head("地标引用与据点评分")
    landmark_rows = tables.get("OW_Landmarks.csv", [])
    district_ids = {r["RowId"] for r in districts}
    shelter_by_district: dict[str, int] = {}
    for r in landmark_rows:
        did = r.get("DistrictId", "").strip()
        if did and did not in district_ids:
            rep.err(f"OW_Landmarks / {r['RowId']}: DistrictId='{did}' 在区域表里不存在")

        e = to_int(r, "Entrances", "OW_Landmarks", rep)
        w = to_int(r, "ReinforceableWalls", "OW_Landmarks", rep)
        s = to_int(r, "Sightlines", "OW_Landmarks", rep)
        wat = to_bool(r, "bWaterWithin200m", "OW_Landmarks", rep)
        ex = to_int(r, "ExitRoutes", "OW_Landmarks", rep)
        lt = to_int(r, "LootWithin300m", "OW_Landmarks", rep)
        claimed = to_float(r, "DefenseScore", "OW_Landmarks", rep)
        can_shelter = to_bool(r, "bCanShelter", "OW_Landmarks", rep)
        if can_shelter:
            shelter_by_district[did] = shelter_by_district.get(did, 0) + 1

        if None in (e, w, s, wat, ex, lt, claimed):
            continue
        calc = shelter_score(e, w, s, wat, ex, lt)
        if abs(calc - claimed) > 1.0:
            rep.warn(
                f"OW_Landmarks / {r['RowId']}: DefenseScore 标称 {claimed:.0f}，"
                f"按公式算得 {calc:.1f}（差 {abs(calc - claimed):.1f}）"
            )

    # 全量版：8 个区域每个都必须至少有一个可过夜的据点
    no_shelter = sorted(d for d in district_ids if shelter_by_district.get(d, 0) == 0)
    if no_shelter:
        rep.err(f"这些区域没有任何可占领据点: {no_shelter}")
    else:
        detail = ", ".join(f"{d}={shelter_by_district[d]}" for d in sorted(shelter_by_district))
        rep.ok(f"8 区均可过夜（据点数量 {detail}）")

    # ---- 感染潮节奏 ----
    rep.head("感染潮节奏")
    tides = tables.get("OW_Tides.csv", [])
    prev_day = 0
    for r in tides:
        day = to_int(r, "TriggerDay", "OW_Tides", rep)
        cnt = to_int(r, "DistrictCount", "OW_Tides", rep)
        dur = to_int(r, "DurationNights", "OW_Tides", rep)
        mult = to_float(r, "ThreatMultiplier", "OW_Tides", rep)
        bonus = to_float(r, "ResourceBonus", "OW_Tides", rep)
        if day is not None:
            if day <= prev_day:
                rep.err(f"OW_Tides / {r['RowId']}: TriggerDay={day} 没有严格递增")
            prev_day = day
        if cnt is not None and not (1 <= cnt <= len(districts)):
            rep.err(f"OW_Tides / {r['RowId']}: DistrictCount={cnt} 超出 1..{len(districts)}")
        if dur is not None and dur <= 0:
            rep.err(f"OW_Tides / {r['RowId']}: DurationNights={dur} 必须 > 0")
        if mult is not None and not (1.0 < mult <= 4.0):
            rep.warn(f"OW_Tides / {r['RowId']}: ThreatMultiplier={mult} 超出常见区间 1.0-4.0")
        if bonus is not None and not (0.0 <= bonus <= 2.0):
            rep.warn(f"OW_Tides / {r['RowId']}: ResourceBonus={bonus} 超出 0-2")

    # ---- 处境事件（不是任务：不允许有"完成/进度"字段）----
    rep.head("处境事件")
    events = tables.get("OW_Events.csv", [])
    forbidden = {"Objective", "QuestId", "Progress", "IsCompleted", "RewardXP"}
    for r in events:
        extra = forbidden & set(r.keys())
        if extra:
            rep.err(f"OW_Events / {r['RowId']}: 出现任务化字段 {sorted(extra)}（违反 D-005）")
        ch = to_float(r, "Chance", "OW_Events", rep)
        if ch is not None and not (0.0 < ch <= 1.0):
            rep.err(f"OW_Events / {r['RowId']}: Chance={ch} 应在 0-1 之间")
        if not r.get("ChoiceA", "").strip() or not r.get("ChoiceB", "").strip():
            rep.err(f"OW_Events / {r['RowId']}: 必须给两个选择（处境 = 二选一，不是任务目标）")
    rep.ok(f"OW_Events: {len(events)} 条，全部为二选一处境")

    print("\n".join(rep.lines))
    print(f"\n结果: {len(rep.errors)} ERR / {len(rep.warns)} WARN")

    if rep.errors:
        return 1
    if args.strict and rep.warns:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
