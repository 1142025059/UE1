# -*- coding: utf-8 -*-
"""枪械几何定义（setup 与 runtime 共用，避免两处各写一份）。

坐标：单位 cm，X = 枪口方向，Y = 右，Z = 上，原点 = 握把中心（手的位置）。
每个零件是一块 BasicShapes/Cube，size 是它在 X/Y/Z 上的厘米尺寸。
"""

CUBE = "/Engine/BasicShapes/Cube.Cube"

MATS = {
    "metal": "/Game/OpenWorld/Materials/M_OW_T_GunMetal.M_OW_T_GunMetal",
    "dark": "/Game/OpenWorld/Materials/M_OW_T_GunDark.M_OW_T_GunDark",
    "wood": "/Game/OpenWorld/Materials/M_OW_T_GunWood.M_OW_T_GunWood",
}

GUNS = {
    0: {
        "name": "M9 手枪",
        "muzzle": 18.0,
        "scale": 1.5,
        "parts": [
            # (零件名, (x, y, z) 尺寸, (x, y, z) 偏移, 材质键)
            ("slide", (20.0, 3.4, 3.8), (7.5, 0.0, 4.6), "metal"),
            ("frame", (15.0, 3.0, 2.6), (5.0, 0.0, 1.6), "dark"),
            ("grip", (4.4, 3.2, 12.5), (-1.8, 0.0, -3.6), "dark"),
            ("sight", (1.6, 1.0, 1.4), (16.0, 0.0, 7.0), "dark"),
        ],
    },
    1: {
        "name": "AK 步枪",
        "muzzle": 58.0,
        "parts": [
            ("receiver", (30.0, 5.2, 7.2), (8.0, 0.0, 3.6), "metal"),
            ("barrel", (36.0, 2.4, 2.4), (39.0, 0.0, 5.2), "dark"),
            ("handguard", (19.0, 4.8, 5.2), (27.0, 0.0, 3.2), "wood"),
            ("stock", (25.0, 4.2, 8.4), (-19.0, 0.0, 1.2), "wood"),
            ("grip", (4.6, 4.0, 11.5), (-1.2, 0.0, -4.8), "wood"),
            ("mag", (6.2, 3.8, 17.5), (12.5, 0.0, -7.8), "metal"),
            ("frontsight", (2.0, 1.2, 5.2), (54.0, 0.0, 8.4), "dark"),
            ("rearsight", (2.4, 2.6, 2.6), (2.0, 0.0, 8.2), "dark"),
        ],
    },
    2: {
        "name": "M870 霰弹枪",
        "muzzle": 67.0,
        "parts": [
            ("receiver", (25.0, 5.2, 7.2), (6.0, 0.0, 3.6), "metal"),
            ("barrel", (50.0, 3.0, 3.0), (41.0, 0.0, 5.6), "dark"),
            ("tube", (42.0, 2.6, 2.6), (37.0, 0.0, 2.0), "metal"),
            ("pump", (15.0, 5.0, 4.8), (25.0, 0.0, 1.8), "wood"),
            ("stock", (27.0, 4.4, 8.8), (-19.0, 0.0, 0.6), "wood"),
            ("grip", (5.2, 4.0, 10.5), (-2.2, 0.0, -4.2), "wood"),
        ],
    },
}


def part_label(gun_idx, part_idx):
    return "OW_Gun%d_%02d" % (gun_idx, part_idx)


def part_tag(gun_idx):
    return "ow_gunw%d" % gun_idx
