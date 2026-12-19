# 天际线2（CS2）上海磁浮高架车站 & 维修调车场 编辑器导入指南（Phase 2.2）

本文档说明如何将基于上海磁浮实景重制的 **`SMTStation`（龙阳路站椭圆管状壳体 + 45° 镂空桁架斜切端头）** 与 **`SMTDepot`（上海磁浮维修基地阶梯厂房 + 3D 立体 `SMT` 徽标）** 导入《城市：天际线 II》资产编辑器并打包测试。

> **核心原则**：两套建筑模型均严格对齐原版 `SubwayStationElevated02` 与 `SubwayYard02` 的轨道、平台与步行网络坐标，**您无需手动重画任何行人路径或站点连线**，仅需替换原版 Prefab 的 `Meshes[0]` 与 `Object Sub Nets` 轨道引用即可。

---

## 一、待导入资源清单

1. **高架车站 (`SMTStation`)**
   - 资产目录：`C:\Users\dell\.gemini\antigravity\scratch\CS2_ShanghaiMaglev\import_ready_buildings\SMTStation\`
   - 网格与贴图：`SMTStation.fbx`（`2368` tris）、`SMTStation_LOD1.fbx`（`380` tris）、`SMTStation_LOD2.fbx`（`260` tris）、5 张 `2048×2048` 8-bit RGBA PBR 贴图（`MaskMap.B = 0`）及 `settings.json`（10 项 `sharedAssets`）
   - 特征还原：2.3:1 扁椭圆统一“磁浮绿”银灰铝合金壳体、侧面横向银色百叶格栅窗、内衬青绿色天花、45° 仰角斜切镂空钢桁架端头，以及临街正面外凸式现代玻璃幕墙进站大堂、悬挑雨棚与无字留白门楣（供 WE 模组自由挂载站名）。
   - UI 图标：`C:\Users\dell\.gemini\antigravity\scratch\CS2_ShanghaiMaglev\thumbnail\SMT_Station_Icon.png`（`256×256` RGBA）
2. **维修调车场 (`SMTDepot`)**
   - 资产目录：`C:\Users\dell\.gemini\antigravity\scratch\CS2_ShanghaiMaglev\import_ready_buildings\SMTDepot\`
   - 网格与贴图：`SMTDepot.fbx`（`1408` tris）、`SMTDepot_LOD1.fbx`（`232` tris）、`SMTDepot_LOD2.fbx`（`216` tris）、5 张 `2048×2048` 8-bit RGBA PBR 贴图（`MaskMap.B = 0`）及 `settings.json`（10 项 `sharedAssets`）
   - 特征还原：高跨主检修库 + 两侧两层附房阶梯体型、钴蓝色金属压型屋面、墨青色顶部檐口收边、内凹深蓝青色横条采光窗、微细竖向压型外墙板，以及前后立面**实体 3D 挤出倒角官方流线型双弧徽标 + Arial Bold 斜体 `SMT` 立体字块**。
   - UI 图标：`C:\Users\dell\.gemini\antigravity\scratch\CS2_ShanghaiMaglev\thumbnail\SMT_Depot_Icon.png`（`256×256` RGBA）

---

## 二、编辑器网格导入与 Prefab 替换步骤

### 1. 导入静态网格（Building / Default）
1. 在 CS2 资产编辑器分别导入目录：
   - `import_ready_buildings/SMTStation`
   - `import_ready_buildings/SMTDepot`
2. 编辑器会自动读取 `settings.json`，识别 `Main + LOD1 + LOD2` 并自动复用 5 张 2048 贴图。

### 2. 先复用 Phase 2.1 轨道组件派生两条配套轨道 Prefab（无需重新建模）
Phase 2.1 导入的 **`SMTGuideway`（Section / 轨道断面）** 可以直接装进原版单线和站台轨道里，**1 分钟内就能派生出站内轨道与调车场单线轨道**，完全不用重新导出任何 FBX：

1. **站台磁浮双线（`SMT_Double_Track_Station`）** —— 用于高架车站内部：
   - **重要**：不要直接把普通双线拖进车站，必须复制原版 **`Double Subway Track - Station Side`**（它才带车站上下客停靠车道）。
   - 复制后立刻**修改资产名称（Prefab Name）**为 `SMT_Double_Track_Station`（删掉 `(copy)`）。
   - 将其中的原版 `Subway Track Section` 条目替换为 Phase 2.1 做好的 **`SMTGuideway` Section**（改法与您做双线主轨道时完全一样）。
   - 在 `UI OBJECT` 里勾选 `Is Debug Object = true`（不占用玩家造轨菜单）并保存。
2. **调车场单线轨道（`SMT_Depot_Track`）** —— 用于调车场内部（也可同步做一条玩家可造的单线）：
   - 先打开原版 `SubwayYard02 (copy)` → 展开 `OBJECT SUB NETS` → 看 `部分 0` 的 `Net Prefab` 名字（通常就是原版单线 `Subway Track` 或调车场专用单线轨道）。
   - 在资产浏览器搜出那条单线轨道并 **Duplicate / 复制**，**修改资产名称**为 `SMT_Depot_Track`（或顺便再复制一条 `SMT_Single_Track` 作为玩家可建的单线磁浮轨道）。
   - 同理只把里面的原版 `Subway Track Section` 替换为 Phase 2.1 的 **`SMTGuideway` Section** 即可。
   - 若仅作调车场内部使用，在 `UI OBJECT` 勾选 `Is Debug Object = true` 并保存；若要给玩家铺单线，则取消勾选并填好本地化名称。

### 3. 高架车站 Prefab (`SMT_Elevated_Station`)
1. 在资产浏览器搜索 **`SubwayStationElevated02`** 并 **Duplicate / 复制**。
2. **第一件事：修改资产名称（Prefab Name）**：将 `SubwayStationElevated02 (copy)` 改为 **`SMT_Elevated_Station`**（切勿保留 `(copy)`，否则易与原版或其他 Mod 冲突且本地化不易匹配）。
3. **`BUILDING PREFAB`**：
   - 将 `Meshes[0] -> Mesh` 替换为导入的 **`SMTStation`**。
   - **保持 `Position = (24.0, 0.0, 0.0)`、`Rotation = (0, 0, 0)`、`LotWidth = 12`、`LotDepth = 7` 不变**。
4. **`OBJECT SUB NETS`（磁浮 + 原版地铁同台换乘配置）**：
   - 原版 `SubwayStationElevated02` 共 6 段 `Double Subway Track - Station Side`（分为前侧一组 `部分 0`、`部分 1`、`部分 2` [`Z = +5.744`] 与后侧一组 `部分 3`、`部分 4`、`部分 5` [`Z = -9.777`]）。
   - **仅将前侧一组（`部分 0`、`部分 1`、`部分 2`）**的 `Net Prefab` 下拉框替换为上一步做好的 **`SMT_Double_Track_Station`**；
   - **完整保留后侧一组（`部分 3`、`部分 4`、`部分 5`）**为原版 **`Double Subway Track - Station Side`** 不变（也可按需要把前后两组对调），同时**保留所有 6 段的 `Bezier Curve`、`Node Index`、`Parent Mesh` 坐标不动**。
   - *换乘原理*：站内两条双线轨道物理平行互不交叉（分别连接磁浮调车场/线路与原版地铁调车场/线路，不会出现列车串轨），但两侧列车共用同一座中央岛式站台与底层站厅，市民下车即可直接在站内跨站台无缝换乘磁浮与地铁；且 `SMTStation` 4 股轨槽均保留原版净空与 `Y = 10.85 m` 站台高程，**无需改动建筑 3D 模型**。
5. **`UI OBJECT` & 本地化名称**：更换图标为 `thumbnail/SMT_Station_Icon.png`，并在保存后的本地化条目中填写中英文名称与简介（见第 5 节汇总表）。

### 4. 磁浮调车场 Prefab (`SMT_Depot`)
1. 在资产浏览器搜索 **`SubwayYard02`** 并 **Duplicate / 复制**。
2. **修改资产名称（Prefab Name）**：将 `SubwayYard02 (copy)` 改为 **`SMT_Depot`**。
3. **`BUILDING PREFAB`**：
   - 将 `Meshes[0] -> Mesh` 替换为导入的 **`SMTDepot`**。
   - **保持 `Position = (0.0, 0.0, 20.0)`、`Rotation = (0, 0, 0)`、`LotWidth = 4`、`LotDepth = 23` 不变**。
4. **`OBJECT SUB NETS`**：
   - 仅将前 2 条进库轨道（`部分 0`、`部分 1`，`Parent Mesh = (0, 0)`）的 `Net Prefab` 替换为上一步做好的 **`SMT_Depot_Track`**（单线磁浮轨道），后 5 条人行道（`Parent Mesh = (-1, -1)`）与所有 Bezier 坐标完全不动。
5. **`UI OBJECT` & 本地化名称**：更换图标为 `thumbnail/SMT_Depot_Icon.png`，填好中英文名称与简介并保存。

### 5. 资产命名与本地化修改核对表

请务必确认以下所有复制出的 Prefab 都已去掉 `(copy)` 后缀，并在打包导出时写入对应的本地化名称（`Title` / `Description`）：

| 原版复制来源 | 建议修改的 Prefab Name | UI 显示建议（中文 / English） | `Is Debug Object` |
| :--- | :--- | :--- | :---: |
| `SubwayStationElevated02` | **`SMT_Elevated_Station`** | 上海磁浮高架换乘站 / Shanghai Maglev Transfer Station | `false` |
| `SubwayYard02` | **`SMT_Depot`** | 上海磁浮维修调车场 / Shanghai Maglev Maintenance Depot | `false` |
| `Double Subway Track - Station Side` | **`SMT_Double_Track_Station`** | （内部站点专用双线磁浮轨道） | **`true`** |
| `SubwayYard02` `部分 0` 对应单线轨道 | **`SMT_Depot_Track`** | （内部调车场专用单线磁浮轨道） | **`true`** |
| *（可选）* 原版单线 `Subway Track` | *`SMT_Single_Track`* | *上海磁浮单线高架轨道 / Single SMT Maglev Track* | *`false`* |

---

## 三、站名牌与 Write Everywhere (WE) 接入说明

1. **`SMTStation` 已做“零硬编码留白设计”**：车站入口正立面雨棚上方预留了平整深银色站牌基板，模型贴图上没有任何写死的静态字样，既避免低分辨率贴图字失真，也方便直接叠加站名。
2. **推荐做法（保持零硬依赖、游戏更新不崩）**：
   - 建筑 Mod 本身**不绑定 C# 依赖或外部 XML 强关联**，这样无论游戏大版本更新还是未装 WE 的玩家都能 100% 稳定加载、不报反序列化错误。
   - 若您本人或订阅玩家希望在站牌显示真实中文/动态站名，可在游戏内启用 **Write Everywhere (`Ctrl + Shift + W`)**，点击车站后直接在入口雨棚基板或站台上方添加文本组件（字体建议系统黑体/思源黑体或 `Arial Bold`，开启微弱夜间自发光），并通过 WE 菜单的 **Save & Export as XML** 导出配置作为“可选配套样式”，既完美适配动态站名又绝对不影响主体 Mod 稳定性。
