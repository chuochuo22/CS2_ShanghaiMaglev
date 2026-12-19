> **敬告：使用或二次开发前请务必阅读以下说明**
> **Notice: Please read the disclaimer below before using or modifying these assets. (English version below)**

# 上海磁浮（SMT）《都市：天际线 2》资产系列
# Shanghai Maglev (SMT) — *Cities: Skylines II* Asset Series

本仓库归档了上海磁浮示范运营线（SMT）系列 4 个独立资产的 Blender 源文件、自动化建模/贴图/校验脚本、导出用 FBX/PBR 资源、导入文档及发布素材，方便后续维护或社区接手更新。成品 `.cok` 包统一通过 **Paradox Mods** 分发（无需任何 DLC 或 Code Mod）。

## Paradox Mods 订阅链接 / Published Assets

| 资产 / Asset | 名称 / Display Name | 链接 / Paradox Mods Link |
| --- | --- | --- |
| 列车 / Train | `上海磁浮（5车）/Shanghai Maglev 5-Car` | https://mods.paradoxplaza.com/mods/172976/Windows |
| 轨道 / Track | `双线磁浮轨道/Double Maglev Track` | https://mods.paradoxplaza.com/mods/172975/Windows |
| 高架换乘站 / Station | `磁浮高架换乘站/Maglev Elevated Station` | https://mods.paradoxplaza.com/mods/172977/Windows |
| 维修调车场 / Depot | `磁浮维修调车场/Maglev Maintenance Depot` | https://mods.paradoxplaza.com/mods/172978/Windows |

---

## 免责声明（中文）

1. 本系列 Mod 的**全部建模**及部分调试工作均由 AI 完成。
2. 制作过程中已通过提示词要求 AI 遵循官方 Mod 制作规范并对模型进行优化，以尽可能适配不同性能的设备。
3. 作者已在游戏内进行人工实机测试，暂未发现明显卡顿、闪退或存档损坏等问题。
4. 作者已本着勤勉审慎的态度，在能力所及范围内借助 AI 对本系列 Mod 进行调试与优化，力求在稳定性、性能开销与视觉表现之间取得较优平衡。**作者保证没有任何损害订阅者利益的主观故意**；但受限于个人知识与技术条件，本系列仍存在部分已知及尚未发现的视觉瑕疵。此外，由于测试场景有限及硬件/Mod 环境差异，不能完全排除对游戏稳定性或性能造成负面影响的可能。**作者无法保证本系列在所有环境下均无负面影响；请在使用前自行评估风险并做好存档备份等防范措施。对于使用本仓库或对应 Mod 引致的任何损失，作者不承担任何责任。**
5. 虽然《都市：天际线 2》的纯资产 Mod 通常较少受游戏版本更新影响，且作者有意长期维护本系列作品，但仍无法承诺永久持续更新，请使用前自行考量停止维护的风险。
6. 本项目仅出于个人兴趣爱好制作，截至发布之日未涉及任何基于本 Mod 或 Paradox Interactive 旗下游戏的盈利行为。出于还原实景的视觉需求，模型中参考使用了现实企业的商标及外观元素；如相关权利方有任何异议，请联系作者，作者深表歉意并将第一时间下架或删除相关内容。
7. 本声明及本页说明同时提供中英文版本；如中英文表述存在任何歧义或冲突，均以中文版本为准。

## 仓库目录结构

```text
.
├── scripts/                  # Python 建模、贴图生成、图标生成与校验脚本（MIT 许可）
├── blend/                    # Blender 4.2 工程源文件（不含自动备份 *.blend1）
├── import_ready/             # 列车导出文件（SMTEndCar / SMTMidCar FBX、PBR 贴图与 settings.json）
├── import_ready_track/       # 轨道导出文件（SMTGuideway / SMTConcreteBed）
├── import_ready_buildings/   # 车站与调车场导出文件（SMTStation / SMTDepot）
├── docs/                     # CS2 资产编辑器导入指南与本地化参考
├── thumbnail/                # 游戏内资产图标（列车/轨道/车站/调车场）
├── release_thumbnails/       # Paradox Mods 封面缩略图（1024×1024）与展示图（1920×1080）
└── release_gallery_english/  # Paradox Mods 英文命名图库 JPG（< 1 MB）
```

> 本地开发备份 `_cs2_backup/`、临时预览渲染 `previews/`、重复原图 `release_gallery_raw/` 及编辑器导出 JSON 已通过 `.gitignore` 排除，避免包含未修改的原版游戏资源或无关大文件。

## 重建与维护指南

### 1. 生成贴图、模型与校验（Blender 4.2 + Python）

建议依次运行以下脚本重新生成对应资产（需安装 Blender 4.2 并在其 Python 环境或系统 Python 中运行）：

1. **贴图与图标**：
   - `scripts/generate_textures.py`（列车贴图）
   - `scripts/generate_track_textures.py`、`scripts/generate_track_icon.py`（轨道贴图与图标）
   - `scripts/generate_building_textures.py`、`scripts/generate_building_icons.py`（车站/调车场贴图与图标）
2. **网格建模与 FBX 导出**（在 Blender 4.2 headless 模式下运行）：
   - `scripts/build_smt_meshes.py`（列车 LOD0–LOD2）
   - `scripts/build_smt_track_meshes.py`（轨道 LOD0–LOD2）
   - `scripts/build_smt_buildings.py`（车站与调车场 LOD0–LOD2）
3. **几何与贴图校验**：
   - `scripts/verify_assets.py`
   - `scripts/verify_track_assets.py`
   - `scripts/verify_building_assets.py`

### 2. 导入《都市：天际线 2》编辑器

请参阅 `docs/` 下的 3 份完整导入指南：
- [docs/CS2_Asset_Editor_Import_Guide.md](docs/CS2_Asset_Editor_Import_Guide.md)（列车）
- [docs/CS2_Maglev_Track_Import_Guide.md](docs/CS2_Maglev_Track_Import_Guide.md)（轨道）
- [docs/CS2_Maglev_Buildings_Import_Guide.md](docs/CS2_Maglev_Buildings_Import_Guide.md)（车站与调车场）

### 3. 关键 CS2 技术踩坑记录（供后续维护参考）

- **移动列车夜间车窗发光修复**：CS2 的 `ObjectInterpolateSystem.UpdateInterpolatedTransforms` 对没有 `Skeleton` 的移动载具会跳过 `AnimateInterpolatedLight`。因此 `SMTEndCar` 与 `SMTMidCar` 的 LOD0 必须包含 1 根单位矩阵 `Root` 骨骼（`ProceduralAnimationProperties`），且对应的 LOD0 `.Geometry` 需带有 `attr13`（`BlendIndices`，`UInt32 × 1`，全 `0`）。
- **列车灯光参数**：`EmissiveProperties` 使用 `purpose: 23`（`Interior1`）；双前照灯 `EffectSource` 聚光灯位置为 `(±0.72, 1.95, 13.65)`，旋转 `(0, 0, 0, 1)`，`m_Intensity: 0.6`。
- **高架车站发光与护罩调整**：已从车站 LOD0 `.Geometry` 中移除 6 个过度发光的扶梯玻璃罩（共 60 个三角形），并将夜间自发光强度下调至 `0.38` 以减轻过曝。
- **调车场发车兼容性**：使用双向磁浮股道配置，可正常派发上海磁浮列车与原版地铁列车。

## 已知不足

- **列车**：大角度急弯或驶过道岔时，车厢连接处可能出现空隙或轻微错位；300 km/h 为理论设定值，尚未在游戏中实测极速。
- **轨道**：道岔交汇处可能存在轻微穿模。
- **高架换乘站**：夜间照明可能偏亮；磁浮轨道道岔处存在穿模；LOD2 远景顶棚显示为深蓝色，而非 LOD0 的浅绿色。
- **维修调车场**：夜间照明可能偏亮。

---

## Notice / Disclaimer (English)

1. **All 3D modeling** and part of the debugging for this asset series were performed with AI assistance.
2. AI was instructed to follow official *Cities: Skylines II* asset guidelines and optimize geometry/LODs to accommodate a wide range of hardware.
3. The author has manually tested these mods in-game and observed no noticeable stuttering, crashes, or save corruption.
4. The author has made diligent efforts to balance stability, performance, and visual quality, with **no intent to harm any subscriber**. However, due to technical limitations, known and unknown visual imperfections remain, and negative impacts on stability or performance in different hardware/mod environments cannot be completely ruled out. **Use at your own discretion, evaluate risks beforehand (e.g., back up saves), and note that the author assumes no liability for any loss or issue arising from using this repository or these mods.**
5. While asset mods rarely require updates for game patches and the author intends to maintain this series, continuous future maintenance cannot be guaranteed.
6. This is a non-commercial hobby project with no monetization as of publication. Real-world company logos and visual likenesses are referenced solely for authenticity; if any rights holder objects, please contact the author for prompt removal.
7. This notice and README are provided in both Chinese and English. In the event of any discrepancy or conflict between the two versions, the Chinese version shall prevail.

## Repository Structure

- `scripts/` — Python scripts for procedural modeling, texture/icon generation, and verification (**MIT**)
- `blend/` — Blender 4.2 source files (auto-backups `*.blend1` excluded)
- `import_ready/` — Train export package (`SMTEndCar`, `SMTMidCar`)
- `import_ready_track/` — Track export package (`SMTGuideway`, `SMTConcreteBed`)
- `import_ready_buildings/` — Station & depot export packages (`SMTStation`, `SMTDepot`)
- `docs/` — Step-by-step CS2 Asset Editor import guides & localization reference
- `thumbnail/` — In-game UI icons
- `release_thumbnails/` — Paradox Mods cover thumbnails (`1024×1024`) and hero screenshots (`1920×1080`)
- `release_gallery_english/` — ASCII-named gallery screenshots (`< 1 MB` JPEG)

## Rebuild & Technical Notes

1. Generate textures & icons via `scripts/generate_*textures.py` and `scripts/generate_*icon*.py`.
2. Build & export LOD0–LOD2 FBX files via `scripts/build_smt_meshes.py`, `scripts/build_smt_track_meshes.py`, and `scripts/build_smt_buildings.py` in Blender 4.2.
3. Validate exports via `scripts/verify_*.py`.
4. Follow the three import guides under `docs/` inside the *Cities: Skylines II* Asset Editor.

**Key CS2 Fixes Preserved in This Series:**
- **Moving train night lighting**: CS2's `ObjectInterpolateSystem.UpdateInterpolatedTransforms` skips `AnimateInterpolatedLight` on moving vehicles without a `Skeleton`. LOD0 meshes (`SMTEndCar` / `SMTMidCar`) require a 1-bone identity `Root` skeleton (`ProceduralAnimationProperties`) plus `attr13` (`BlendIndices`, `UInt32 × 1`, all `0`s) on LOD0 `.Geometry`, with `EmissiveProperties` set to `purpose: 23` (`Interior1`) and dual headlights at `(±0.72, 1.95, 13.65)`, rotation `(0, 0, 0, 1)`, `m_Intensity: 0.6`.
- **Station night bloom**: Six glowing escalator glass hoods (60 triangles) were stripped from the LOD0 geometry, and night emissive intensity was lowered to `0.38`.
- **Depot dispatch**: Dual-way maglev bays configured to dispatch both Maglev and vanilla Subway trains cleanly.

## Known Issues

- **Train**: Gaps or slight misalignment between cars on sharp curves or switches; 300 km/h is a configured max speed (not yet verified in-game).
- **Track**: Minor clipping may occur at track switches/turnouts.
- **Elevated Station**: Night lighting may appear slightly bright; clipping at Maglev switches; LOD2 canopy renders dark blue instead of LOD0 light green.
- **Maintenance Depot**: Night lighting may appear slightly bright.

## License / 开源协议

See [LICENSE](LICENSE) for full terms:
- **Code / Scripts** (`scripts/*.py`): **MIT License**
- **3D Models, Textures, Icons, Docs & Media**: **CC BY-NC-SA 4.0**
- **Third-Party Trademarks**: Remain the property of their respective owners (excluded from the open-source grant).
