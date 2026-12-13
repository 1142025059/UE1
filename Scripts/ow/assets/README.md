# Sculta 道具管线 · 使用笔记

> 来源：`wrong-nebula/sculta`（前身 Forma）｜GPL-3.0｜纯 Rust 无头建模引擎｜本机已实测 v0.4.6 (WASM)
> 归属：@A 世界层道具美术｜版本控制友好：**源头是 `.sculta` 文本脚本，产物才是二进制**

## 1. 为什么用它，而不是手搓 Blender 脚本

| | Sculta | 无头 Blender + bpy |
| --- | --- | --- |
| 体积 | 1.7 MB（WASM 0.8 MB） | 953 MB |
| 冷启动+导出 | ~15 ms（实测 212–632 ms 含编译） | ~1.3 s |
| 选面方式 | `top_rim` / `outer_rim` / `vertical` 语义选择器 | 顶点/边索引，模型一偏全废 |
| 水密校验 | 默认 `--strict`，`WT=ok NM=0` | 要自己写检查 |
| UV | `unwrap()` LSCM 自动展开 + MaxRects 打包 | 要写 bpy 操作 |
| LOD | `decimate(ratio=)` QEM | 要写 Decimate 修改器 |
| 多格式 | GLB / STEP / 3MF / STL / OBJ / .blend | 全支持但慢 |
| 适合 | **硬表面、参数化、建筑构件、道具** | 角色、雕刻、动画、材质合成 |

## 2. 本机跑法（已验证）

```bash
# 0 安装：不用装，npx 直接拉 WASM 版（Node 22 已验证）
npx -y sculta-3d --help

# 1 建模 + 导出 GLB + 四视图预览 + 几何体检
cd "D:/_workspace/ue_pro/ue_01/我的项目"
npx -y sculta-3d eval --strict --unit m --critique \
  --out Scripts/ow/assets/out/SM_OW_X.glb \
  --render Scripts/ow/assets/out/SM_OW_X_quad.png --size 640 \
  Scripts/ow/assets/SM_OW_X.sculta

# 2 只体检（CI 用）
npx -y sculta-3d lint --unit m --critique Scripts/ow/assets/SM_OW_X.sculta
```

`--strict` 默认开启：非水密流形直接 exit 3。**不要关掉。**

## 3. 踩过的坑（照抄能省你一小时）

1. **注释是 `#`，不是 `//`**。用 `//` 会报 `unexpected character '—'`（它把 `//` 之后当表达式）。
2. **`at=` / `rot=` 是图元参数，不是管道算子**。
   - ✅ `box(2.4, 0.14, 0.22, at=(0,0,0.94))`
   - ❌ `box(2.4,0.14,0.22) | at=(0,0,0.94)` → `expected '(', got '='`
   - 管道里要用 `move(x,y,z)` / `rot(rx,ry,rz)`
3. **多部件必须加 `--scene`**，否则"只导出最后修改的那个 part"，你会以为模型丢了。
4. **`--critique` 才是真正的质量门**。它会报 `FLOATING_SHELL`（同一 part 里有两块互不相连的壳）、
   `INTERSECTING`（穿模）、`DISJOINT`（悬空）、薄壁分布。**只跑 `--strict` 不够。**
5. **旋转是绕自身中心的**，所以做 A 字架这类结构要手算偏移：
   `yc = 半长 × sin(倾角)`，否则腿的顶端会甩到梁外面去（我第一版就错在这）。
6. **管道里的 `rot()` / `move()` 是绕世界原点的**，不是绕件自己的中心。
   所以 `torus(..., at=(0.148,0,0.31)) | rot(0,90,0)` 会把件甩到 `z=-0.31` —— 顺序必须
   先 `rot` 再 `move`：
   - ✅ `torus(0.040, 0.008) | rot(0,90,0) | move(0.148, 0, 0.310)`
   - ❌ `torus(0.040, 0.008, at=(0.148,0,0.310)) | rot(0,90,0)`
   （消防栓的装饰环就是这么飞掉的，`bbox` 里 `z=-0.20` 一眼能看出来）
7. **`cut()` 切出完全封闭的内腔 → 报 `FLOATING_SHELL`**。预制件上的吊装孔、凹槽，
   要么开口到外表面（让切口与外面连通），要么干脆不做。隔离墩的吊孔第一版是
   封在里面的，lint 立刻报了 3 个壳。
8. **`bevel` 半径别顶满短边一半**。0.14 高的沙袋用 `bevel(all, 0.062)` 会把上下平面
   全切掉，三层一叠就是"三明治"，层间漏光。取 `0.035` 留平面，再让层间压接 22 mm。
9. **`bevel(edges, w, segs=3)` 的 `segs>1` 只支持棱柱/边缘边**，box 会静默降级成
   1 段倒角（只给 WARN）。想要圆角别指望它，换大半径 1 段或多段堆。
10. **中间变量会被 lint 当成独立 part**：`bag` 已经 `add()` 进 `wall` 了，
    `--critique` 仍会报 `PART_INTERSECTION: bag<->wall`。这是误报，不影响 GLB 导出。
11. **导出的 GLB 是 Y-up**，而 Sculta 内部是 Z-up。所以从 GLB 读回来的 `size` 是
    `(x, 高, 深)`，写文档/表格时要换回 `(宽, 深, 高)` —— 不然路灯会显示成"0.98 × 4.95 × 0.46"。

## 4. 已验证产物（14 件，全部 `WT=ok NM=0`）

尺寸按 UE 口径 **宽 × 深 × 高（米）**。GLB 里的顶点数比 `.sculta` 报告的略多，因为导出时
法线/UV 接缝会分裂顶点 —— 属正常。

| 资产 | 类别 | 尺寸 (m) | V / F | GLB |
| --- | --- | --- | --- | --- |
| `SM_OW_Weapon_Crowbar` | 武器 | 0.82 × 0.06 × 0.23 | 343 / 266 | 13 KB |
| `SM_OW_Weapon_FireAxe` | 武器 | 0.36 × 0.04 × 0.87 | 699 / 534 | 26 KB |
| `SM_OW_Weapon_PipeSpear` | 武器 | 0.04 × 0.04 × 1.52 | 1385 / 1368 | 53 KB |
| `SM_OW_Weapon_SpikedClub` | 武器 | 0.20 × 0.20 × 0.87 | 3815 / 3076 | 138 KB |
| `SM_OW_Container_WoodCrate` | 容器 | 0.62 × 0.48 × 0.46 | 728 / 476 | 27 KB |
| `SM_OW_Container_AmmoBox` | 容器 | 0.44 × 0.29 × 0.28 | 380 / 204 | 14 KB |
| `SM_OW_Prop_OilDrum` | 资源 | 0.61 × 0.61 × 0.91 | 2010 / 2428 | 78 KB |
| `SM_OW_Barricade_Spike` | 工事 | 2.40 × 0.92 × 1.40 | 1316 / 858 | 47 KB |
| `SM_OW_Defense_Sandbag` | 工事 | 2.62 × 0.28 × 0.42 | 1396 / 680 | 49 KB |
| `SM_OW_Prop_JerseyBarrier` | 工事 | 2.00 × 0.60 × 0.81 | 88 / 52 | 4 KB |
| `SM_OW_Arch_WallWindow` | 建筑 | 3.02 × 0.28 × 3.30 | 294 / 236 | 12 KB |
| `SM_OW_Prop_Container` | 建筑 | 6.09 × 2.47 × 2.59 | 1296 / 844 | 47 KB |
| `SM_OW_Prop_StreetLamp` | 场景 | 0.98 × 0.46 × 4.95 | 1020 / 906 | 38 KB |
| `SM_OW_Prop_FireHydrant` | 场景 | 0.31 × 0.23 × 0.50 | 2726 / 2846 | 103 KB |

合计 **14.8 K 三角面 / 649 KB**。全部最低点 z=0（导入 UE 不埋地），单位按米建模，
UE 导入 GLB 自动 ×100 转 cm。

### 出图与统计

```bash
# 工程版：真实 PBR 材质，适合导 UE
python Scripts/ow/ow_glb_stats.py          # 解析 GLB 出准确 V/F/尺寸 → out/asset_stats.json

# 展示版：换成中性磨砂灰，只为人眼看几何（工程版材质 metallic 0.6~0.85，
# 无头软渲染没有环境贴图 → 全黑）
python Scripts/ow/ow_preview_assets.py     # → out/<name>_view.png

# 画廊（一次性看全，可直接给协作者看）
Scripts/ow/assets/asset_gallery.html
```

## 5. 在"块面拼装法"里怎么用（对应 Docs/04 第 11.1 节）

Sculta 正好能批量产出**过场空间**的构件，把手工时间全省下来给 27 个地标：

```
批量生成（一次跑完，脚本化）
  ├─ 楼体块面   box + shell(open_top) + 窗户阵列 array()
  ├─ 围墙/栅栏  box + array + bevel
  ├─ 集装箱     box + bevel + 波纹板（extrude2d + array）
  ├─ 电线杆     cyl + array
  ├─ 车辆残骸   box 堆叠 + bevel + deform（撞凹感）
  └─ 路障/铁马  已验证 ✔
        ↓ GLB + decimate 出三档 LOD
UE 导入 → 自动生成简易碰撞 → 只对地标手工精修
```

**分工判断**：Sculta 做"量"，手工/Blender 做"脸"。27 个地标是玩家记住的地方，值得手工；
其余 2.8 km² 是过场，交给 Sculta 批量。

## 6. 不能干什么（别指望）

- ❌ **角色 / 有机体**：丧尸的肌肉走向、衣服褶皱 → 它没有真正的雕刻笔刷（`deform` 是参数化变形，不是笔刷）
- ❌ **动画 / 骨骼**：完全不做
- ❌ **材质合成**：`mat()` 只给 PBR 数值，没有贴图烘焙、没有 Substance 那套
- ❌ **UV 布局的艺术性**：`unwrap` 是几何最优，不是美术最优；贴图接缝要人工调
- ⚠️ **高模细节**：适合"精度够用"，不适合"经得起特写"

所以：**街区块、道具、建筑外壳 → Sculta；丧尸、角色、招牌贴图 → 另找工具（Blender / UE 内置）。**

---

## 7. 实时光照质检台 `asset_viewer.html`

Sculta 出的是**素模 + PBR 数值**，它自己的渲染器是固定 studio 光照、无环境贴图。
所以 `.sculta` 自带的 PNG 只能看形状，看不了质感 —— 那批图"像玩具"就是这个原因，不是模型错。

`asset_viewer.html` 是专门补这一段的：**几何不动、材质数值不动**，只在渲染端补齐真实感。

### 启动（必须走 http，不能双击开 file://）

```bash
cd "D:/_workspace/ue_pro/ue_01/我的项目/Scripts/ow/assets"
python -m http.server 8765 --bind 127.0.0.1
# 浏览器打开 http://127.0.0.1:8765/asset_viewer.html
```

依赖在 `vendor/`（three.js r169 + GLTFLoader + BufferGeometryUtils，已本地化，不联网）。

### 它补了什么

| 项 | 做法 | 为什么原来像玩具 |
| --- | --- | --- |
| 环境光照 | 程序化黄昏天空 → PMREM 生成 IBL | 无环境贴图时，`metallic 0.8` 没有可反射的东西 = 黑铁 |
| 主光 / 轮廓光 / 机位补光 | 三点布光，轮廓光跟随相机 | 单一方向光，物体边缘和背景糊在一起 |
| 软阴影 | 2048 PCFSoft，阴影相机按物件自动 fit | 没有影子 = 物体像贴纸浮在空中 |
| 接触地面 | 径向渐隐坞台（alphaMap）+ 颗粒贴图 | 一整片地板会抢戏，也会把背景染成一坨棕 |
| 色调映射 | ACESFilmic + 曝光 1.38 | 线性输出高光会硬切成白块 |
| **程序化做旧** | `onBeforeCompile` 注入 GLSL | 纯色平涂是玩具感的第一来源 |
| **法线扰动** | 噪声梯度改 `normal`，只在稀疏处起凹坑 | 表面太顺滑，高光是均匀一片 |
| 方向性纹理 | 噪声沿最长轴拉伸（`uStretch`） | 各向同性噪声 → 木箱像霉斑，不像木纹 |

做旧的四层（全部按世界坐标算，物件再转也不会"贴图滑动"）：

```
① 色相不均   0.90 + 0.22 × 多尺度噪声
② 漆面褪色   非金属去饱和 + 微提亮（风化是"褪"出来的，不是"糊"上去的）
③ 污垢       低处堆积 + 竖向流挂
④ 锈蚀       硬边团块，只对 metalness > 0.46 的件生效
```

### 交互

- 拖拽旋转 / 滚轮缩放 / 空格开关自动旋转
- **做旧强度滑杆**：0% = 原始材质，100% = 完整做旧 —— 这是判断"渲染端到底补了多少"最快的方法
- 「纯色对比」按钮 = 做旧滑到 0

### 出图参数（headless Chrome 批量出图用）

```
?id=SM_OW_xxx   指定资产
&clean=1        隐藏全部 UI
&spin=0         关闭自动旋转
&rot=1.05       固定机位角度
```

批量出图（**必须带 GPU**，`--disable-gpu` 走 SwiftShader 会慢到超时）：

```bash
CH="/c/Users/86138/AppData/Local/Google/Chrome/Application/chrome.exe"
for id in SM_OW_Weapon_Crowbar SM_OW_Prop_Container; do
  timeout 120 "$CH" --headless=old --no-sandbox --hide-scrollbars \
    --window-size=1200,900 --virtual-time-budget=10000 \
    --screenshot="out/hero2/${id}_hero.png" \
    "http://127.0.0.1:8765/asset_viewer.html?id=$id&clean=1&spin=0&rot=1.05"
done
```

### 两条坑（会白费你时间的那种）

1. **URL 参数解析必须放在所有 `let` 声明之后**。放在前面会撞上 `theta` / `autoRot` 的暂时性死区，
   整个 module 直接抛错 → 页面全黑，且控制台不一定会喊。
2. **headless 截图别加 `--disable-gpu`**。SwiftShader 跑这个 shader（每像素 4 次 fbm）会几分钟出不了一张图，
   带 GPU 是 4~7 秒。

## 8. 这套方案的边界（诚实说）

程序化做旧能补到"看起来是实物"，补不到"照片级"。差在这几处：

- **没有贴图**：`baseColor / roughness / normal` 全靠 shader 现算，缺少手绘的锈迹走向、水渍边界、贴纸残片
- **没有 AO**：物件内部的缝隙（沙袋层间、集装箱波纹槽）没有环境遮蔽，只能靠阴影近似
- **几何细节不够**：真实撬棍有锻造锤痕、边缘卷刃，这里只有干净的扫掠体
- **布料类做不到**：沙袋的褶皱、麻袋的松垮 —— Sculta 没有柔性模拟，只能做"圆角方块"

再往上要走的顺序是：**UE 里做材质实例（贴图 + 顶点色）> Substance 出图集 > Blender 精修地标**。
先用 8 个免费 PBR 材质库（ambientCG / Poly Haven）在 UE 里贴一轮，比继续调 shader 划算得多。

