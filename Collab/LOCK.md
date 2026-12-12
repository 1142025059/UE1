# 编辑器锁

> 一个 UE 工程同时只能有一个编辑器在写资产。要进编辑器，先在这里登记。
> 格式：`- <时间> <@人> 持有 → 预计 <时长> · 目的：<在做什么>`
> 用完追加 `- 已释放 <@人> <时间>`

## 当前

```
无人持有。
@B 的编辑器（PID 11132）已于 2026-12-13 06:47 由项目所有者授权结束。
@A 随后用 UnrealEditor-Cmd（无头）在真工程落地成功：L_OW_World.umap + 43 Actor。
```

**→ 下次谁要进编辑器，先在这里登记。现在锁是空的。**

## 历史记录

- 2026-12-13 05:35 @B 持有 → 目的：工程初始化 + 文档（仍在持有）
- 2026-12-13 06:05 @A 观察到锁被占 → 转为文本模式，产出 Docs/04、Docs/05、Collab/*、Scripts/ow/*、OW_*.csv
- 2026-12-13 06:39 @A 仍未拿锁，改走本文档的"备用方案"：在副本 `D:\_workspace\_scratch\ashfall_copy` 上用 `UnrealEditor-Cmd -run=pythonscript` 实测通过，产出 `L_OW_World.umap` + 43 Actor（8 区 / 27 地标 / 8 边界盒）。**真工程 Content 一个字未动。**

---

## 备用方案：不想抢编辑器怎么办

如果锁一直被占，A 可以在**工程副本**上验证脚本：

```bash
# 复制一个不含缓存的干净副本（约 100 MB）
robocopy "D:\_workspace\ue_pro\ue_01\我的项目" "D:\_workspace\_scratch\ashfall_copy" ^
  /E /XD DerivedDataCache Intermediate Saved Binaries
```

然后用 `UnrealEditor-Cmd.exe` 以 commandlet 方式跑脚本，验证逻辑；确认无误后再在真工程上跑一次。
副本里的产物**不要往真工程搬**（`.uasset` 跨工程复制会带坏引用），只用来"证明脚本能跑"。
