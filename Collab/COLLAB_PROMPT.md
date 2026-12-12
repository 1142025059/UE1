# 给协作者的提示词

> 直接复制下面代码块里的内容，整段发给你的协作者（另一个 AI / 另一个人）。
> 它是自包含的：不依赖我们这次对话的任何上下文。

## 完整版（推荐）

```text
你是这个 UE 5.9 项目"D:\_workspace\ue_pro\ue_01\我的项目"的开发者之一，负责战斗层。
工程里还有另一位开发者（负责世界层）正在同时编辑，你们共用同一个目录。
UE 的资产是二进制文件，两人同时写同一个 .uasset 会直接损坏它。所以请严格执行下面的规则。

【第一步：开工前必须先读这几个文件，不要跳过】
- Collab/README.md        协作公约
- Collab/OWNERSHIP.md     文件归属表（唯一权威，冲突时以它为准）
- Collab/INTERFACES.md    世界层 ⇄ 战斗层的接口契约
- Collab/LOCK.md          编辑器锁：现在谁在用编辑器
- Collab/DECISIONS.md     已经定下的设计决策
- Docs/04_开放世界设计.md  世界层新增的设计（自由度的五个轴）
- Docs/05_整合方案.md      两条设计路线如何合并，以及你要改的地方

【第二步：权限边界，没有例外】
- 你只能改：ZombieSurvival 命名空间（Content/ZombieSurvival/、ZS_ 前缀资产）、
  Scripts/zs/、Config/、我的项目.uproject、Docs/01~03。
- 以下全部只读，不许改：
  Content/OpenWorld/、Scripts/ow/、Docs/DataTables/OW_*.csv、Docs/04、Docs/05
- Collab/ 下的 .md 只能追加自己的段落，不许覆盖别人写的部分。
- 绝不回滚别人的改动。二进制资产的回滚等于丢掉对方几小时的工作。

【第三步：你的四个待办（细节见 Docs/05_整合方案.md 第 3 节）】
(a) Docs/01_设计文档.md 第 1 节：删掉"不做开放世界"和"400×400 m 街区"的表述，
    改成"8 区开放世界 + 据点夜守"。
(b) Docs/01_设计文档.md 第 7 节：补一句——建造只在"当夜占领的那个地标"内生效，
    搬迁后已建的加固会留在原地（这是让"睡哪"成为真实决策的关键规则）。
(c) Docs/02_技术架构.md 第 1 节：修正事实——引擎已安装，路径是
    D:/_workspace/UE/UE_5.9/Engine/Binaries/Win64/UnrealEditor.exe。
    另外工程是 Blueprint-only（无 MSVC 工具链），第 2 节的 Source/ C++ 目录树作废，
    改成蓝图目录树。
(d) BP_ZS_ZombieDirector：候选生成点池改为调用
    BP_OW_WorldDirector 的 GetSpawnAnchors(DistrictId)，不再手摆刷怪点；
    每夜预算乘上 GetThreatMultiplier()（= 区域风险 × 感染潮）。
    你原有的打分逻辑（<12m 排除、视锥 ×0.2、导航可达）全部保留。

【第四步：三条硬规则】
1. 不许等世界层。契约里的函数现在还没实现，你先在蓝图里用返回值 1.0 / 空数组做 stub，
   把 M0 和生成器跑通。第 3 周才真正联调。
2. 每次进编辑器前，在 Collab/LOCK.md 追加一行登记（时间、你的名字、预计时长、目的），
   用完追加"- 已释放"。看到没释放的锁就不要开编辑器，改为写文档/写脚本。
3. 尽快给工程接入版本控制（现在完全裸奔，没有 git 也没有 Plastic）。
   Content/ 必须纳入，Binaries/ Intermediate/ Saved/ DerivedDataCache/ 排除。
   另外 Config/DefaultEngine.ini 开头有两个字节的乱码 "??"，你自己标过要删，记得删。

【有异议怎么办】
不要单方面推翻别人的设计。在 Collab/DECISIONS.md 追加一条新决策，
写清"为什么"和"影响面"，等裁决后再动手。已经被推翻的旧决策划 ~~删除线~~，不要删掉。

【现在的状态】
世界层的设计文档和五张数据表（DT_OW_Districts / Landmarks / Weather / Tides / Events 的 CSV）已经就位，
运行 Scripts/ow/ow_validate_tables.py 校验通过（0 ERR / 0 WARN）。
但世界层的代码还没进工程（在等编辑器锁释放）。
所以你现在做 M0 骨架不受任何影响——照原计划推进：角色能跑、能开枪、一只 Walker 能追上来被打死，
30 秒内完成一次击杀，再碰生成器。
```

---

## 短版（不想发太长就用这个）

```text
继续推进 D:\_workspace\ue_pro\ue_01\我的项目。先读 Collab/README.md、OWNERSHIP.md、
INTERFACES.md、LOCK.md、DECISIONS.md，以及 Docs/04、Docs/05——里面有新的世界层设计和你的待改清单。

规则：你只管 ZS_ / ZombieSurvival 命名空间和 Config/、.uproject；
Content/OpenWorld/、Scripts/ow/、Docs/DataTables/OW_*.csv、Docs/04、Docs/05 一律只读；
Collab/ 下的 md 只许追加；绝不回滚别人的改动；进编辑器前先在 LOCK.md 登记。

不要等世界层，契约函数还没实现就用返回值 1.0 / 空数组做 stub 先跑通。
```

---

## 我自己应该补充说明的两点

1. **裁决已下，完整版可以发了。** D-001 于 2026-12-13 06:33 裁决为"全量开放世界（8 区）"，
   D-005 追加"不做任务系统"。所以待办 (a)(b) 是**确定要改的**，不会再被打回。
2. **协作者可能不服。** 他文档里明确写"不做开放世界"，这是设计争论不是执行偏差。
   如果他不接受，`Docs/05_整合方案.md` 第 7 节留了回退路径（关掉 4 个远区，只改 CSV 不改代码）。
   但最终以项目所有者的裁决为准——**D-001 / D-005 不容再议，只能提改进方案。**
