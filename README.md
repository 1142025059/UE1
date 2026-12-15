# 我的项目 · 末日探索（UE 5.9）

第三人称 3D 自由末日探索游戏。玩法层是 **Python 运行时**（不依赖 C++ 编译），只在编辑器里 Play。

## 怎么玩

1. 用 `D:/_workspace/UE/UE_5.9/Engine/Binaries/Win64/UnrealEditor.exe` 打开 `我的项目.uproject`
2. 关卡 `/Game/OpenWorld/Maps/L_OW_World`（默认地图，一般已自动打开）
3. 点 **Play**，进游戏后鼠标点一下画面锁定视角

| 操作 | 键 |
|---|---|
| 移动 / 冲刺 | W A S D / Shift |
| 视角 / 机瞄 | 鼠标 / 右键 |
| 开火 | 左键 或 F |
| 换弹（阵亡时是重生） | R |
| 换枪 | 1 / 2 / 3，或 Q 循环 |
| 拾取补给箱 | E（走到箱子 3.8 米内） |
| 跳跃 | 空格 |

## 现在有什么（v0.8）

- **城市**：101 栋有真实窗洞/窗框/玻璃的建筑，281 件街道道具，111 个补给箱
- **敌人**：26 只僵尸，4 种体型（胖 / 普通 / 大臂 / 半身），会绕开建筑追人、受击硬直、死亡后倒地消失
- **武器**：M9 手枪、AK 步枪、M870 霰弹枪，真实射线命中、墙体遮挡、爆头 ×2.1、曳光弹、枪口闪光、后坐力
- **生存**：血量、脱战回血、阵亡重生；补给箱给弹药，每开 3 个给一个医疗包
- **探索指引**：HUD 显示所在区域、最近补给箱距离、已拾取数量
- **音效**：31 条 CC0 音效（枪声 / 僵尸 / 脚步 / 命中 / 换弹 / 环境风声）

## 目录

| 路径 | 内容 |
|---|---|
| `Content/Python/ow_game.py` | 玩法运行时主文件（枪械、敌人、HUD、相机、拾取） |
| `Content/Python/ow_*.py` | 关卡搭建、僵尸/玩家模型、枪械定义、自测脚本 |
| `Content/OpenWorld/` | 关卡、建筑网格、材质、音频 |
| `Content/Characters/Poly/` | Quaternius 的僵尸与幸存者模型（CC0） |
| `Scripts/ow/` | 生成建筑/枪械网格的脚本与资产清单 |
| `Docs/` | 设计文档、资产清单、更新日志、截图 |

## 自测命令（无窗口，约 1 分钟）

把 `<引擎>` 换成 `D:\_workspace\UE\UE_5.9\Engine\Binaries\Win64\UnrealEditor-Cmd.exe`：

```powershell
# 战斗回归：自动瞄准头部开火，看命中/爆头/击杀
& "<引擎>" "我的项目.uproject" -RenderOffScreen -nosplash -owtest -owhead -stdout -windowed -ResX=1280 -ResY=720
# 绕障：玩家躲在楼后，看僵尸能不能绕过来
& "<引擎>" "我的项目.uproject" -RenderOffScreen -nosplash -owstuck -stdout -windowed -ResX=1280 -ResY=720
# 真窗口截图：城市 / 僵尸近景
& "<引擎>" "我的项目.uproject" -nosplash -owshot  -stdout -windowed -ResX=1600 -ResY=900
& "<引擎>" "我的项目.uproject" -nosplash -owzshot -stdout -windowed -ResX=1600 -ResY=900
```

运行日志在 `D:\_workspace\_scratch\ow_runtime.log` 和 `ow_test.log`。

## 已知不足

- 只能在编辑器里 Play，不能打包成独立 exe（本机 C++ 工具链不完整）
- 建筑不能进室内；僵尸是简单绕障，不是完整寻路网格
- 幸存者模型没有开火/换弹动画，后坐力是程序化表现
- HUD 文字偏小（引擎调试字体不支持缩放）
