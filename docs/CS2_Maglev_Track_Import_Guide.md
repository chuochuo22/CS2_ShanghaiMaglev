# 上海磁浮混合梁轨道（第二阶段第一步 · 无缝平滑版）—《都市：天际线 2》导入与配置指南

本方案基于天际线 2 底层渲染机制做了彻底拆解与重构，针对性解决此前出现的全部 4 个问题：
1. **删除 `Curve Properties`（核心突破！）**：在 CS2 底层，`Curved` 着色器**不挂载 `Curve Properties`** 才走“三次贝塞尔平滑弯曲（`COLOSSAL_GEOMETRY_DEFAULT`）”；一旦挂上 `Straight Tiling = true`，每段直模就会被强行按直线弦长硬拼成“折线”，并在短于 `6.192 m` 的变坡节点处被裁剪成 `0` 个批次（直接造成 2 米断层）。去掉 `Curve Properties` 并统一采用与原版 `Subway Rails Mesh` 完全一致的 **`64.0 m` 标准长度**后，**弯道平滑弧形、变坡节点零割裂、远景 LOD 零接缝**。
2. **主梁与防沙混凝土道床拆分（彻底解决进出站道岔斜穿穿模）**：
   - **`SMTGuideway`（`2.28 m` 窄 T 型定子主梁）**：全程一直渲染（含道岔、变坡节点）；
   - **`SMTConcreteBed`（`4.00 m` 防沙混凝土底板，0 额外显存跨文件夹共享 `SMTGuideway` 贴图）**：勾选 **`Require Clear`**——正常路段与高架全程盖住沙砾，一进车站紧邻道岔口自动隐藏，再也不会斜切穿模。
3. **独立专用图标与本地化**：`thumbnail/SMT_Track_Icon.png`（`256×256` RGBA）+ `SMTDoubleMaglevTrack` 双语本地化。

---

## 一、 导出资产清单（`import_ready_track/` 下共 2 个文件夹）

位于 `C:\Users\dell\.gemini\antigravity\scratch\CS2_ShanghaiMaglev\import_ready_track\`：
1. **`SMTGuideway/`（`2.28 m` 窄主梁）**
   - `SMTGuideway.fbx`（`768` 面）、`_LOD1.fbx`（`288` 面）、`_LOD2.fbx`（`128` 面），长度 **`64.000 m`**（`Z ∈ [-0.250, +0.520] m`）
   - 4 张 `1024×1024` 8-bit RGBA 共享贴图 + `settings.json`（含 `"materialTemplate": "Curved"` 与 `8` 条 `sharedAssets`）
2. **`SMTConcreteBed/`（`5.05 m` 单边延展防沙混凝土底板，内 `2.00 m` / 外 `3.05 m`）**
   - `SMTConcreteBed.fbx`（`192` 面）、`_LOD1.fbx`（`80` 面）、`_LOD2.fbx`（`48` 面），长度 **`64.000 m`**（内侧严丝合缝贴合中线，外侧延伸至 `+3.05 m` 完整盖住 `Subway Shoulder 2` 全部 1m 碎石带并嵌入护墙内壁 5 cm，高度 `Z ∈ [-0.250, -0.130] m`）
   - **0 张独立贴图**（通过 `settings.json` 的 `12` 条跨文件夹 `sharedAssets` 复用 `../SMTGuideway/`，同含 `"materialTemplate": "Curved"`）
3. **专用图标**：`C:\Users\dell\.gemini\antigravity\scratch\CS2_ShanghaiMaglev\thumbnail\SMT_Track_Icon.png`

---

## 二、 CS2 资产编辑器组装步骤

### 2.1 同时导入 `SMTGuideway` 与 `SMTConcreteBed`
1. 打开 **Editor → Asset Importer**，路径选中 `C:\Users\dell\.gemini\antigravity\scratch\CS2_ShanghaiMaglev\import_ready_track`。
2. 同时勾选 **`SMTGuideway`** 和 **`SMTConcreteBed`**（或分两次各自导入），**Prefab Preset 选 `No Preset`**。
3. 核对下方 **`SURFACEPOSTPROCESSOR → materialTemplate`** 显示为 **`Curved`**（若覆盖旧版请先删除本地旧草稿再导入）。
4. 点击 **Import**。

### 2.2 切勿添加 `Curve Properties`！（如果之前添加过请删除）
- 在 **Asset Browser → Render Prefabs** 确认 **`SMTGuideway Mesh`** 与 **`SMTConcreteBed Mesh`** 下**没有任何 `CURVE PROPERTIES` 组件**（保持与原版 `Subway Rails Mesh` 完全一致：仅有 `RENDER PREFAB` 与 `LOD PROPERTIES`）。如果更新自上一版，打开 `SMTGuideway Mesh` 点击 `CURVE PROPERTIES` 右侧垃圾桶删除并 **Save**。

### 2.3 复制 `Oneway Subway Lane 4` → `SMTGuidewayLane`（关键配置）
1. 在 **Asset Browser** 搜索 **`Oneway Subway Lane 4`** → **`⋯` → Duplicate and edit**，重命名为 **`SMTGuidewayLane`**。
2. 展开 **`Meshes`**：
   - 点垃圾桶**删除 `部分 2`、`部分 3`、`部分 4`**，只保留 **`部分 0`** 与 **`部分 1`**（总数 `2`）；
   - **`部分 0`**：`Mesh` 设为 **`SMTGuideway Mesh`**，下方 7 个 `Require...` **全部不勾选**；
   - **`部分 1`**：`Mesh` 设为 **`SMTConcreteBed Mesh`**，下方 **仅勾选 `Require Clear`**，其余 6 个 `Require...` 全部不勾选。
3. 核对 **`TRACK LANE`**：`Track Type = Subway`、`Width = 4.000`、`Max Curviness = 2.500`、`Twoway = false`，点击 **Save**。

### 2.4 复制 `Subway Track Piece 4` → `SMTGuidewayPiece4`
1. 在 **Render Prefabs** 搜索 **`Subway Track Piece 4`** → **`⋯` → Duplicate and edit**，重命名为 **`SMTGuidewayPiece4`**。
2. 展开 **`NET PIECE LANES` → `Lanes` → `部分 0`**：将 `Lane` 设为 **`SMTGuidewayLane`**，点击 **Save**。

### 2.5 复制 `Subway Track Section 4` → `SMTMaglevSection4`
1. 搜索 **`Subway Track Section 4`** → **`⋯` → Duplicate and edit**，重命名为 **`SMTMaglevSection4`**。
2. 展开 **`Pieces`**：仅将 **`部分 1`** 与 **`部分 2`**（`Subway Track Piece 4`）替换为 **`SMTGuidewayPiece4`**，其余 10 项保持原样，点击 **Save**。

### 2.6 复制 `Double Subway Track` → `SMTDoubleMaglevTrack` 并打包
1. 搜索 **`Double Subway Track`** → **`⋯` → Duplicate and edit**，重命名为 **`SMTDoubleMaglevTrack`**。
2. 展开 **`Sections`**：仅将 **`部分 2`、`部分 3`、`部分 6`、`部分 7`** 替换为 **`SMTMaglevSection4`**，其余 6 项及高架桥墩配置保持原样。
3. **`Speed Limit`**：填 **`600`**（`300 km/h`）或 **`860`**（`430 km/h`）。
4. **`UI OBJECT → Icon`**：选择 `C:\Users\dell\.gemini\antigravity\scratch\CS2_ShanghaiMaglev\thumbnail\SMT_Track_Icon.png`。
5. **`本地化`（Localization）**：填写 `zh-HANS`（名称：`上海磁浮双线轨道`；描述：`上海磁浮示范线双线高速常导磁浮导轨，支持 300-430 km/h，兼容原版高架与隧道。`）与 `en-US`（`Shanghai Maglev Double Track`）。
6. 先点击 **Save**，再对 **`SMTDoubleMaglevTrack`** 点 **`⋯` → Share** 打包即可！
