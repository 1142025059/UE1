# 归属表 · 唯一权威

> 规则：**文件属于谁，只有谁能改。** 需要别人负责的文件变更 → 提需求，不要自己动手。
> **A = 阿瑞（世界层）** · **B = 协作者（战斗层）**

## 1. 目录级

| 路径 | 归属 | 说明 |
| --- | --- | --- |
| `Content/OpenWorld/` | **A** | 我的全部资产：区域、地标、锚点、天气、据点标记 |
| `Content/ZombieSurvival/` | **B** | 你的全部资产：角色、丧尸、武器、HUD |
| `Content/Common/` | **共同只读** | 两人都要引用但不许改的东西（共享材质、通用音效） |
| `Content/Developers/` | 各自 | UE 个人沙盒区，随便放，不纳入交付 |
| `Scripts/ow/` | **A** | Python 生成脚本 |
| `Scripts/zs/` | **B** | Python 生成脚本 |
| `Docs/01~03_*.md` | **B** | 已有设计/架构/资产清单 |
| `Docs/04_开放世界设计.md` | **A** | |
| `Docs/05_整合方案.md` | **A** | |
| `Docs/DataTables/*.csv`（无前缀） | **B** | ZombieTypes / WaveTable / Weapons / LootTable |
| `Docs/DataTables/OW_*.csv` | **A** | 区域 / 地标 / 天气 |
| `Collab/`（全部） | **共同追加** | 只许追加自己的段落，不许覆盖 |

## 2. 资产名前缀

UE 里同名资产会互相覆盖，前缀就是隔离墙。

| 前缀 | 类型 | 归属 |
| --- | --- | --- |
| `DT_OW_*` | DataTable | A |
| `DA_OW_*` | DataAsset | A |
| `BP_OW_*` | Blueprint | A |
| `L_OW_*` | Level | A |
| `SM_OW_*` / `M_OW_*` | 网格 / 材质 | A |
| `DT_*`（无 OW） | DataTable | B |
| `BP_ZS*` / `BP_Zombie_*` | Blueprint | B |
| `WBP_*` / `HUD_*` | UI | B（世界层 HUD 需求由 A 提，B 实现） |
| `L_Street01` | Level | B |

**判定口诀：资产名里没有 `OW_`，就默认是 B 的。** 这比"用途判断"可靠。

## 3. 类名前缀（Blueprint 类也一样）

| 前缀 | 归属 | 例子 |
| --- | --- | --- |
| `OW` / `UOW` / `AOW` | A | `AOWSpawnAnchor`、`UOWClockSubsystem` |
| `ZS` / `UZS` / `AZS` | B | `AZSZombieDirector`、`UZSGameState` |

## 4. 双方都要碰的那 4 个文件（最容易撞）

| 文件 | 谁改 | 约定 |
| --- | --- | --- |
| `Config/DefaultEngine.ini` | **B**（主） | A 只读。A 需要改配置 → 提需求。<br>⚠️ 已知问题：文件开头有两字节 `??`，B 自己标了要删，A 不动。 |
| `Config/DefaultGame.ini` | **B** | 同上 |
| `Config/DefaultInput.ini` | **B** | Enhanced Input 归你；我需要新 InputAction 时提需求 |
| `我的项目.uproject` | **B** | 加插件由 B 做（A 若需插件先提需求） |

## 5. 跨归属引用怎么表达

不允许：A 的蓝图 `Cast To AZSGameMode`。
允许：

- A 只引用 **B 定义在 `INTERFACES.md` 里的公开接口**（Subsystem / 委托 / 标签 / DataTable 字段）。
- B 同理。
- 需要新的跨模块能力 → 先写进 `INTERFACES.md` 再实现。

## 6. 版本控制建议

工程现在**没有** git / Plastic 标记（本机装了 Plastic SCM，但工程没初始化）。

强烈建议 B 在编辑器里先做一次 `File > Initialize Project with Source Control`（Plastic 或 Git LFS）。
二进制资产没有版本控制 = 一次误操作永久丢失，这个项目目前是"裸奔"状态。

`.gitignore` 至少要排除：`Binaries/` `Intermediate/` `Saved/` `DerivedDataCache/` `*.sln`
但 **`Content/` 必须进版本控制**。
