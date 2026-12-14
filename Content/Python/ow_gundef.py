# -*- coding: utf-8 -*-
"""枪械模型定义（setup 与 runtime 共用，避免两处各写一份）。

坐标：单位 cm，X = 枪口方向，Y = 右，Z = 上，原点 = 握把中心（手的位置）。
网格由 Scripts/ow/gen_guns.py 用 Sculta 生成，导入到 /Game/OpenWorld/Meshes/Guns。
parts: (零件名, 网格路径, 材质键, (x, y, z) 偏移 cm)
"""

GUN_MESH_DIR = "/Game/OpenWorld/Meshes/Guns"

MATS = {
    "metal": "/Game/OpenWorld/Materials/M_OW_T_GunMetal.M_OW_T_GunMetal",
    "dark": "/Game/OpenWorld/Materials/M_OW_T_GunDark.M_OW_T_GunDark",
    "wood": "/Game/OpenWorld/Materials/M_OW_T_GunWood.M_OW_T_GunWood",
}

GUNS = {
    0: {
        "name": "M9 手枪",
        "muzzle": 18.5,
        "scale": 1.4,
        "parts": [
            ("metal", "%s/SM_OW_Gun_Pistol/StaticMeshes/metal" % GUN_MESH_DIR, "metal", (0.0, 0.0, 0.0)),
            ("polymer", "%s/SM_OW_Gun_Pistol/StaticMeshes/polymer" % GUN_MESH_DIR, "dark", (0.0, 0.0, 0.0)),
        ],
    },
    1: {
        "name": "AK 步枪",
        "muzzle": 67.0,
        "scale": 1.0,
        "parts": [
            ("metal", "%s/SM_OW_Gun_Rifle/StaticMeshes/metal" % GUN_MESH_DIR, "metal", (0.0, 0.0, 0.0)),
            ("wood", "%s/SM_OW_Gun_Rifle/StaticMeshes/wood" % GUN_MESH_DIR, "wood", (0.0, 0.0, 0.0)),
        ],
    },
    2: {
        "name": "M870 霰弹枪",
        "muzzle": 77.0,
        "scale": 1.0,
        "parts": [
            ("metal", "%s/SM_OW_Gun_Shotgun/StaticMeshes/metal" % GUN_MESH_DIR, "metal", (0.0, 0.0, 0.0)),
            ("wood", "%s/SM_OW_Gun_Shotgun/StaticMeshes/wood" % GUN_MESH_DIR, "wood", (0.0, 0.0, 0.0)),
        ],
    },
}

# 枪械零件网格的源文件（导入用）
SOURCES = {
    "SM_OW_Gun_Pistol": ["metal", "polymer"],
    "SM_OW_Gun_Rifle": ["metal", "wood"],
    "SM_OW_Gun_Shotgun": ["metal", "wood"],
}


def part_label(gun_idx, part_idx):
    return "OW_Gun%d_%02d" % (gun_idx, part_idx)


def part_tag(gun_idx):
    return "ow_gunw%d" % gun_idx
