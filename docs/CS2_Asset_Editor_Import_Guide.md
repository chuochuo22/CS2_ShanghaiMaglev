# 上海磁浮列车 SMT（第一阶段）—《都市：天际线 2》官方资产编辑器导入指南

本指南用于将已生成的游戏级模型与 PBR 贴图在《都市：天际线 2》（CS2）内置 **Editor（资产编辑器）** 中导入、组装为 **5 节编组地铁制式（Subway）** 客运列车并打包测试。

> **重要命名规范说明**：CS2 官方 `AssetUtils.ParseName` 按下划线 `_` 切分资产字段，**基础资产名内部不能包含下划线**，因此本资产包严格采用 `SMTEndCar` 与 `SMTMidCar` 命名，完整包含主模型、`_LOD1`、`_LOD2` 与 `settings.json` 贴图共享配置。

---

## 一、资产清单与地铁限界规格

位于 `C:\Users\dell\.gemini\antigravity\scratch\CS2_ShanghaiMaglev\import_ready\`：

1. **头车 / 尾车目录 `SMTEndCar/`**（长 `27.196 m` × 宽 `3.28 m` × 车体高 `4.00 m`，含车顶天线总高 `4.24 m`）
   - `SMTEndCar.fbx`（主模型）、`SMTEndCar_LOD1.fbx`、`SMTEndCar_LOD2.fbx`
   - **全列车共享的一套** `2048×2048` 8-bit RGBA 贴图：`SMTEndCar_BaseColor.png`、`SMTEndCar_MaskMap.png`、`SMTEndCar_Normal.png`、`SMTEndCar_ControlMask.png`、`SMTEndCar_Emissive.png`
   - `settings.json`（配置 `LOD1` 与 `LOD2` 共享主模型全部 5 张贴图）
2. **中间车目录 `SMTMidCar/`**（长 `24.768 m` × 宽 `3.28 m` × 高 `4.00 m`）
   - `SMTMidCar.fbx`（主模型）、`SMTMidCar_LOD1.fbx`、`SMTMidCar_LOD2.fbx`
   - **无重复 PNG 贴图**：通过 `settings.json` 使用官方相对路径 `../SMTEndCar/SMTEndCar_*.png` 让主模型、`LOD1`、`LOD2` 全部直接共享头车那一套贴图（显存与贴图体积直接减半）
3. **缩略图**：已独立存放于 `thumbnail/SMT_Thumbnail.png`（`512×512` 透明底渲染图，移出 `import_ready/` 以避免批量导入扫描冲突）

> **CS2 原版地铁限界与弯道防穿模核对**：
> - **车宽**：`3.28 m`（严格低于 CS2 原版地铁站台限界 `3.30 m`，进站绝不蹭站台）。
> - **车高**：含车顶鲨鱼鳍天线总高 `4.24 m`（严格低于 CS2 原版地铁隧道净高 `4.30 m`）。
> - **编组总长**：5 节编组 `128.70 m`（严格低于 CS2 原版地铁最小站台 `148 m`，可完整停靠）。
> - **底部净空与缩进式风挡（防转弯穿模）**：裙摆最低点 `Z = 0.08 m`，预留第二阶段磁浮“工”字梁抱轨槽；所有车厢连挂端已改为 **34 cm 缩进式窄橡胶褶皱风挡（宽 `2.48 m` vs 车体宽 `3.28 m`）**，相邻白色车体间自带 `0.68 m` 净退让间隙，过小半径弯道时不会互啃穿模。

---

## 二、在 CS2 内置资产编辑器中导入模型与检查自发光

### 2.1 打开 Asset Importer
1. 启动《都市：天际线 2》（建议使用 `--disableModding` 或空白 Playset 进入编辑器，避免代码 Mod 冲突）。
2. 在编辑器界面底部中央点击 **Asset Importer**，打开右侧导入面板。

### 2.2 导入头车与中间车（导入前无 3D 预览）
1. **Project Root Directory**：选择 `C:\Users\dell\.gemini\antigravity\scratch\CS2_ShanghaiMaglev\import_ready`。
2. **Asset Folder**：选择整个 `import_ready` 批量导入，或依次导入同级并列放置的 `SMTEndCar` 和 `SMTMidCar`（因 `SMTMidCar` 通过相对路径 `../SMTEndCar/` 共享贴图，两个文件夹需并列位于同一父目录下，且最终打包进同一个 `.cok` 包）。
3. **Prefab Preset**：下拉选择 **`No Preset`**。
4. 直接点击 **Import**（CS2 的 Asset Importer 在点击 Import 前没有 3D 预览窗，导入后会在场景中检查）。
   - 编辑器会自动编译并写入 `%USERPROFILE%\AppData\LocalLow\Colossal Order\Cities Skylines II\ImportedData\`。
   - *(官方 Wiki 提示：如果使用 `settings.json` 单独导入共享贴图资产时出现窗户或贴图偏暗，重启一次编辑器即可刷新。)*

### 2.3 在 Workspace 与 3D 视口检查模型、LOD 与自发光（Emissive Properties）
1. 导入完成后，在左侧 **Workspace（工作区）** 面板或 **Asset Browser** 中，找到 `SMTEndCar Mesh` 和 `SMTMidCar Mesh`（**不要选 `LOD1`/`LOD2`**，LOD 会自动继承主模型配置）。
2. 选中主模型的 **Render Prefab**，在右侧 **Inspector（检查器）** 面板往下翻找 **`Emissive Properties`** 组件：
   - 如果导入器已自动识别 `*_Emissive.png`，该组件会自动出现在 Inspector 中；
   - 如果**未看到**该组件，点击 Inspector 底部的 **`Add Component`**，搜索并添加 **`Emissive Properties`**。
3. 展开 **`Single Lights` → `Element 0`** 进行夜间验证：
   - 勾选 **`Preview State`**，并将编辑器的环境时间调至**夜晚**，即可在放置于场景的列车上实时看到前照白灯、内侧红尾灯与客室/门窗暖光亮起；
   - **`Purpose`** 下拉菜单保持与原版地铁主网格一致的用途类型。

---

## 三、组装 EU 地铁（Subway）5 节编组列车

1. 在资产浏览器的 **Add Asset / Prefabs** 中搜索原版地铁客运列车，**优先选择 `EU`（欧洲）风格的地铁多单元列车模板**（`SubwayEngine01` / `SubwayCar01`）：
   - 复制出两份载具模板（头车引擎 + 中间车厢）。
2. 在右侧 **Inspector** 中配置核心字段：
   - **Prefab Name**：`SMTShanghaiMaglev5Car`（无下划线更稳妥）
   - **本地化名称与简介**：参考同目录 [localization.json](file:///C:/Users/dell/.gemini/antigravity/scratch/CS2_ShanghaiMaglev/docs/localization.json) 填入 `zh-HANS` 与 `en-US`。
   - **主车厢网格（Lead / Engine Mesh）**：替换为刚导入的 **`SMTEndCar Mesh`**。
   - **Trailers（拖车/编组车厢列表）**（按从前到后共 4 节拖车，加头车合计 5 节）：
     1. `SMTMidCar`（2 号中间车）
     2. `SMTMidCar`（3 号中间车）
     3. `SMTMidCar`（4 号中间车）
     4. `SMTEndCar`（5 号尾车，勾选 **Invert / 反向反转 180°** 使流线车头朝后）
   - **关键车辆、连挂防穿模与客运参数**：
     - `Max Speed`（最高速度）：**`83.33`**（单位为 `m/s`，即 **`300 km/h`**）
     - `Acceleration`（加速度）：建议 `1.5` ~ `2.0`
     - `Braking`（制动力）：建议 `1.8` ~ `2.2`
     - `Bogie Offset`（转向架/悬浮架偏移，**防转弯外甩**）：头车与中间车均建议设为 **`X = 1.20, Y = 1.20`**（让两端尽量贴近轨道中心线沿曲线旋转，模拟上海磁浮两端悬浮架铰接轨迹，避免车端过度外甩）
     - `Attach Offset`（车厢连挂偏移，**防转弯漏缝与内侧穿模**）：中间车 `SMTMidCar` 设为 **`X = 0.04, Y = 0.04`**，头尾车 `SMTEndCar` 设为 **`X = 0.00, Y = 0.04`**（让橡胶褶皱风挡轻微预压 8 cm，弯道外侧绝不漏出缝隙，同时两侧白色车体仍保留约 `0.60 m` 净空不会穿模）
     - `Passenger Capacity`（定员）：头车 `90` × 2 + 中间车 `131` × 3 = **总计 `573` 人**
   - **缩略图**：在 UI Object 组件中指定 `thumbnail/SMT_Thumbnail.png`。

---

## 四、试跑与打包（`.cok`）注意事项

1. **原版地铁轨限速提示**：
   - 第一阶段使用原版地铁高架/地面轨运行（无接触网，视觉纯正）。如果想在第一阶段提前体验 `300 km/h` 飞驰，可用社区模组 **Road Builder** 复制一条高限速（`350 km/h`）的无架空线轨道。
   - 后续**第二阶段**我们将专门制作配套的上海磁浮“工”字梁高架/地面轨道、高架车站与磁浮调车场。
2. **保存与打包（`.cok`）**：
   - 在左上角点击 **Save** 保存所有 `.Prefab`、`.Prefab.cid` 与资产包；通过编辑器工作区打包导出 `.cok` 文件。
   - **清理提示**：若后续发布到 Paradox Mods 并自己订阅测试，请先移走或清空 `AppData\LocalLow\Colossal Order\Cities Skylines II\ImportedData\` 中对应的本地导入目录。
