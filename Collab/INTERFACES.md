# 接口契约 · 世界层 ⇄ 战斗层

> 这是两个模块之间**唯一允许的接触面**。契约之外的东西，谁都不许直接引用。
> 改契约流程：先改本文件 → 在 `DECISIONS.md` 记一条 → 再动实现。
> 维护者：@A

## 0. 为什么不用 C++

本机没找到 MSVC 工具链，工程是 Blueprint-only。所以契约用 **Actor + Event Dispatcher + Blueprint 变量** 表达，而不是 C++ 类。
好在 Blueprint 的 Event Dispatcher 就是委托，语义一样，只是命名加了 `BP_` 前缀。

---

## 1. A 提供（B 消费）

### 1.1 `BP_OW_WorldDirector`（Actor，必须放在 Persistent Level，全场唯一）

世界层的大脑。B 只**读**它的变量、**绑定**它的事件、**调用**它的查询函数。

**公开变量（B 只读）**

| 变量 | 类型 | 含义 |
| --- | --- | --- |
| `GameDay` | int | 第几天，从 1 开始 |
| `ClockHour` | float | 0.0–24.0 游戏内时刻 |
| `Phase` | `EOW_Phase` | 当前相位 |
| `SecondsToNightfall` | float | 距天黑还有多少秒；白天时是"预警倒计时"的唯一来源 |
| `CurrentDistrict` | FName | 玩家当前所在区域 ID（`R04` / `C02` …） |
| `bPlayerSheltered` | bool | 玩家是否在"今晚据点"范围内 |
| `NightThreatMultiplier` | float | 本夜威胁倍率 = 区域风险 × 感染潮 × 天气 |

**事件分发器（B 绑定）**

| 事件 | 参数 | B 应该做什么 |
| --- | --- | --- |
| `OnPhaseChanged` | `EOW_Phase NewPhase` | `Night` → 启动预算导演；`Dawn` → 停止并结算 |
| `OnDistrictChanged` | `FName DistrictId` | 刷新 HUD 的区域名 / 换环境音 |
| `OnWeatherChanged` | `EOW_Weather NewWeather` | 调视野、雾、音效 |
| `OnNightResolved` | `int NightIndex, bool bSurvived` | 你已经做完了，A 用它推进世界状态 |

**函数（B 调用）**

| 函数 | 返回 | 用途 |
| --- | --- | --- |
| `GetSpawnAnchors(FName DistrictId)` | `Array<BP_OW_SpawnAnchor>` | **预算导演的候选点池**，替代你自己摆刷怪点 |
| `GetThreatMultiplier()` | float | 乘到 WaveTable 的 `Budget` 上。这是"同一个夜晚，不同区域不同难度"的唯一开关 |
| `IsNight()` | bool | 便利函数，等价 `Phase == Night` |
| `GetShelterScore(Actor Landmark)` | float | 据点评分，给"睡哪"决策用的 UI |

> ⚠️ B 不要在生成器里自己扫 Actor 找锚点，走 `GetSpawnAnchors`。否则我改区域布局会打断你。

### 1.2 `BP_OW_SpawnAnchor`（Actor）

我在地图里铺的生成点。**类定义归我，实例摆放归我，读取归你。**

| 变量 | 类型 | 含义 |
| --- | --- | --- |
| `DistrictId` | FName | 属于哪个区域 |
| `AnchorRole` | `EOW_AnchorRole` | `Door` / `Window` / `Alley` / `Street` / `Rooftop` / `Interior` |
| `bHotspot` | bool | 门、窗、上一夜的破口 → **你的打分权重 ×2** |
| `bEnabled` | bool | 被堵死/塌了的锚点，我置 false |

你原有的打分逻辑（距离 < 12 m 排除、视锥 ×0.2、导航可达检查）**完全保留**，锚点只是把你的"候选点池"从手摆换成区域化。

### 1.3 数据表（我在 `Content/OpenWorld/Data/` 生成）

| 表 | 行结构 | 谁读 |
| --- | --- | --- |
| `DT_OW_Districts` | `FOWDistrictRow` | 双方（你读 `ThreatBase`、`EnemyMix`） |
| `DT_OW_Landmarks` | `FOWLandmarkRow` | 双方（你读 `DefenseScore` 决定夜守强度） |
| `DT_OW_Weather` | `FOWWeatherRow` | 我 |

Schema 见 `Docs/DataTables/OW_*.csv` 的第二行（UE 的类型行）。

---

## 2. B 提供（A 消费）

| 接口 | 说明 |
| --- | --- |
| `BP_ZS_GameMode` 的 `OnNightResolved(NightIndex, bSurvived)` | 夜晚结束 → A 推进世界状态（感染潮、区域沦陷、资源刷新） |
| `BP_Zombie_*` 的 `ThreatCost` 语义 | A 不问细节，只信 `ZombieTypes.csv` 的 `ThreatCost` 列 |
| `BP_ZSCharacter` 的位置 | A 用它算"回防距离/时间"，只读 `GetActorLocation()` |

A **不需要**你的背包/武器/血量。任何"世界层要显示血量"的需求，都是 HUD 归你，A 不碰。

---

## 3. 命名与标签

### 3.1 枚举

```
EOW_Phase      : Dawn | Day | Dusk | Night
EOW_Weather    : Clear | Overcast | Rain | Storm | Fog | Ashfall
EOW_AnchorRole : Door | Window | Alley | Street | Rooftop | Interior
EOW_DistrictRing : Near | Mid | Far | Extreme
```

### 3.2 Actor Tag（字符串，双方都能读，不需要 Cast）

| Tag 格式 | 谁打 | 用途 |
| --- | --- | --- |
| `OW.District.<Id>` | A | 触发器判定玩家进入哪个区 |
| `OW.Shelter.<Id>` | A | 标记"可过夜地标" |
| `ZS.Hotspot` | B | 你如果运行时动态加了破口，打这个 tag，我下帧把它当热点 |

**Tag 是唯一允许的"弱耦合"通道**——两边都能读，谁都不用 Cast 谁。

### 3.3 存档

| Slot 名 | 归属 | 内容 |
| --- | --- | --- |
| `ASHFALL_ZS_<n>` | B | 夜数、废料、武器、防御物耐久 |
| `ASHFALL_OW_<n>` | A | 世界状态：搜空的容器、塌掉的建筑、区域感染潮、已占领据点 |

两个 slot 互不覆盖。读档顺序：A 先恢复世界 → B 再恢复玩家/据点。

---

## 4. 相位边界（最容易扯皮的地方）

```
ClockHour   5   7              18   20        5
            │Dawn│     Day      │Dusk│  Night  │
             └────┴──────────────┴────┴─────────┘
```

- **Dawn (5–7)**：进入白天。A 广播 `OnPhaseChanged(Dawn)`。B 停止生成、结算。
- **Day (7–18)**：自由探索。A 全权负责。B 只处理战斗/搜刮交互。
- **Dusk (18–20)**：预警。A 广播 `SecondsToNightfall` 递减。**B 不主动弹 UI**，倒计时由 A 提供数值、B 的画布显示。
- **Night (20–5)**：A 广播 `Night`，B 的导演接管。A 继续跑时钟（决定何时天亮），但不干预刷怪。

> 一句话：**时钟是我的，刷怪是你的。** 我告诉你"现在是夜里第几分钟、这一夜还剩多少威胁预算的倍率"，你自己决定怎么花。
