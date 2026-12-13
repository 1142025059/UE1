# 任务看板

> 状态：`TODO` / `DOING` / `BLOCKED` / `DONE`
> 只改自己名下的行。要给别人加任务，用 `[需求]` 前缀并在描述里写清验收标准。

## A · 世界层（阿瑞）

| # | 任务 | 状态 | 备注 |
| --- | --- | --- | --- |
| A1 | 开放世界设计文档（全量 8 区） | DONE | `Docs/04_开放世界设计.md` v1.0，含"无任务"章节 |
| A2 | 两路线整合方案 | DONE | `Docs/05_整合方案.md` v1.0 |
| A3 | 协作公约 + 归属 + 契约 | DONE | `Collab/` |
| A4 | OW 数据表（区域 8 / 地标 27 / 天气 6） | DONE | `Docs/DataTables/OW_*.csv` |
| A4b | OW 感染潮表（8 档）+ 处境事件表（6 条） | DONE | `OW_Tides.csv` / `OW_Events.csv` |
| A5 | `Scripts/ow/ow_scaffold_editor.py` 编辑器脚手架 | DOING | 已写 8 区版本，**未跑**（等编辑器锁）｜06:39 修正根路径 bug：`/OpenWorld` → `/Game/OpenWorld`，否则 UE 报 "does not map to a root" |
| A5b | `Scripts/ow/ow_validate_tables.py` 数据表校验器 | DONE | 5 张表全过：0 ERR / 0 WARN |
| A6 | 6 个街区块白模（Corner/Straight/T/DeadEnd/Plaza/Industrial） | TODO | 放 `Content/Common/Blocks/` |
| A7 | `BP_OW_WorldDirector` 昼夜时钟 + 相位广播 | BLOCKED | 依赖编辑器锁 |
| A8 | `BP_OW_SpawnAnchor` + 地标围边程序化铺点 | BLOCKED | 依赖编辑器锁 |
| A9 | 世界状态存档（搜空/塌陷/感染潮/沦陷） | TODO | |
| A10 | P1 关卡：R04 + C02 共 9 地标 | TODO | |
| A11 | P2~P4 关卡：I03/B00 → H01/W05 → F07/M09 | TODO | |
| A12 | 世界坐标表 + 锚点生成器 | DONE | `Scripts/ow/ow_world_layout.py` → `OW_WorldLayout.csv`（35 行真实坐标）；`Scripts/ow/ow_worldgen.py` **已在工程副本实测**：生成 `L_OW_World.umap` + 43 Actor（8 区中心 / 27 地标 / 8 区域边界盒），Tag 全对 |
| A13 | 把 A12 落到真工程 | DONE | 06:48 已落地：`Content/OpenWorld/Maps/L_OW_World.umap` + 43 Actor（8/27/8，OTHER=0）。踩坑：真工程 DDC 被占会 Fatal，须加 `-DDC-ForceMemoryCache` |
| A14 | Sculta 道具资产第一批（14 件） | DONE | 07:00–07:20：4 武器 + 3 容器 + 3 工事 + 4 建筑场景。全部 `WT=ok NM=0`。源在 `Scripts/ow/assets/*.sculta` |
| A15 | **实时光照质检台** `asset_viewer.html` | DONE | 07:30–08:05：three.js + 程序化 HDRI + 三点布光 + 软阴影 + 程序化做旧（色相/褪色/污垢/锈蚀/法线扰动/方向性纹理）。补上了 Sculta 渲染器缺的环境贴图，14 件全部重出产品图 `out/hero2/` |
| A15b | 沙袋墙几何返工（v3） | DONE | 袋子倒角改 `segs=3, r=0.048`，层高压到 0.098（压接≈圆角半径），横向 step 0.470 挤压 —— 修掉"三层饼干悬空"。**布料褶皱它是做不了的，这是能力边界** |
| A15 | 6 个街区块白模用 Sculta 出（替代手搭） | TODO | 接 A6；`SM_OW_Arch_WallWindow` 已是模块化基础件 |
| A16 | 地标外壳（27 个）批量出 GLB | TODO | 先在 P1 的 9 个地标上验证 |

## B · 战斗层（协作者）

| # | 任务 | 状态 | 备注 |
| --- | --- | --- | --- |
| B1 | 设计/架构/资产清单 | DONE | `Docs/01~03` |
| B2 | 4 张 DataTable CSV | DONE | 待导入成 `.uasset` |
| B3 | M0：角色能跑能开枪、Walker 能追能死 | DOING | |
| B4 | 预算制生成器 `BP_ZS_ZombieDirector` | TODO | 锚点池改走 `GetSpawnAnchors` |
| B5 | 行为树（Approach/Attack/Stagger/Breach） | TODO | |
| B6 | HUD（血量/弹药/废料/倒计时） | TODO | 倒计时数值取 `SecondsToNightfall` |

## 跨人

| # | 任务 | owner | 状态 |
| --- | --- | --- | --- |
| X1 | 裁决 D-001：接不接受开放世界融合 | 你（项目所有者） | **DONE · 2026-12-13 06:33 · 全量 8 区 + 不做任务系统** |
| X2 | 工程接入版本控制（GitHub `1142025059/UE1`，SSH + Git LFS） | A | **DONE** · 06:57 已推 `main`，31 文件 / 0.2 MB，`.umap` 走 LFS |
| X3 | 删掉 `DefaultEngine.ini` 首行两字节 `??` | B | TODO · A 不碰 |
| X4 | 修正 `02_技术架构.md` 第 1、2 节（引擎路径 / 作废 C++ 目录树） | B | TODO |
| X5 | 契约首次联通：A 广播 `OnPhaseChanged(Night)` → B 的导演启动 | A+B | TODO |

---

## 已知风险

| 风险 | 谁扛 | 说明 |
| --- | --- | --- |
| 蓝图跑不动大规模锚点打分 | A+B | 锚点池按区域切片，只给当前区 + 相邻区的锚点，别全图扫 |
| 开放世界流式加载把 @B 的地图搞乱 | A | 我另开 `L_OW_Region_*` 子关卡，不动 `L_Street01` |
| 两人同时改 Content 导致资产损坏 | 双方 | 靠 `LOCK.md` 硬纪律 |
