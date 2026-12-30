# Figure Studio 开发文档

更新日期：2026-12-30（1.2.0 双文字箭头、多行换行、文本框与三页签检查器）
仓库根目录：`figure-studio/`

本文档记录项目定位、架构、数据模型、布局与画布实现、测试方式和已知边界，面向继续开发或接手维护的人。用户操作说明见 [USER_GUIDE.md](USER_GUIDE.md)。

## 文档导航

- [使用手册](USER_GUIDE.md)：面向用户的操作说明
- [贡献指南](../CONTRIBUTING.md)：开发环境、代码约定、测试与 PR 要求
- [支持说明](../SUPPORT.md)：提问、报告问题与支持范围
- [安全策略](../SECURITY.md)：私密漏洞报告
- [行为准则](../CODE_OF_CONDUCT.md)：社区交流规范
- [更新日志](../CHANGELOG.md)：版本记录
- [引用信息](../CITATION.cff)：如何引用本项目

## 1. 项目定位

科研论文多图组图桌面工具。导入多张图片后自动/手动排版，添加分图序号、虚线边框、图片间箭头与英文图注，导出 PNG/PDF。界面是 Apple 风格，基于 PySide6/Qt，画布坐标统一用毫米。

当前状态：可日常使用，源码和单文件 exe 都已构建；核心流程有自动化测试和截图验收。

## 2. 运行与打包

源码运行：

```bash
python main.py
python main.py path\to\figure.figureproj
```

无黑窗启动：双击 `start_silent.vbs`（绝对路径找 `pythonw.exe`，找不到才回退 PATH）。

打包：

```bash
python -m PyInstaller --noconfirm --clean FigureStudio.spec
```

或双击 `build_exe.bat`。产物：`dist\FigureStudio.exe`（约 47 MB，onefile、无控制台）。exe 内已带 `assets` 和 Qt 图片/SVG 插件；资源路径在 `app/theme.py` 里通过 `sys._MEIPASS` 处理。

依赖：Python 3.10+、PySide6 6.6+。开发与打包环境为 Windows 11、Python 3.13、PySide6 6.12、PyInstaller 6.22；开发依赖见 `requirements-dev.txt`（PySide6、Pillow、PyInstaller）。图片读写用 Qt 插件，已验证 JPG/PNG/TIFF/WebP。

## 3. 目录结构

```
main.py                 入口；支持传入 .figureproj
app/
  models.py             Project/Panel/LayoutSettings/ArrowSettings/Label/Border/Caption
  layout.py             smart/vertical/grid/content/manual 五种布局与内容感知
  content.py            图像内容分类、视觉权重
  canvas.py             PanelItem、ArrowItem、FigureScene、FigureView（全部画布交互）
  arrow_router.py       箭头避让路由、端口选择、跨线辅助
  graphic_arrows.py     文本框 + 18 种图形形状路径、多行自动折行 text_path() 与 GraphicShapeItem
  inspector.py          右侧三页签（排版/标注/导出）、折叠卡片与上下文按需显示
  panel_list.py         左侧列表、缩略图、拖拽排序、逐行删除
  exporter.py           PNG/TIFF/PDF 导出与剪贴板渲染，与预览共用 scene
  project_io.py         工程 JSON、_assets 图片归档与孤立素材清理
  preview.py            预览窗口
  help_dialog.py        使用帮助、关于窗口与外部链接
  version.py            版本、作者、仓库地址等元数据
  theme.py              颜色、QSS、图标、应用图标、frozen 资源路径
  widgets.py            Section/Card/Segmented/Toggle/Slider/ColorButton 等
assets/                 SVG 图标、应用 ico/png
docs/                   USER_GUIDE.md、DEVELOPMENT.md、README 截图
tests/                  见第 11 节
scratch/                测试截图、验收工程、导出样例（临时区，已忽略）
.github/                Issue/PR 模板、CODEOWNERS、Dependabot、Windows 打包工作流
SUPPORT.md              支持说明与提问入口
FigureStudio.spec       PyInstaller 配置（含 version_info.txt）
build_exe.bat           一键打包
README.md / README.en.md 中英文用户说明
LICENSE                 MIT
```

## 4. 坐标与渲染

- `QGraphicsScene` 单位 = 1 mm。视图 zoom 只改 `QGraphicsView` 变换。
- 布局返回的 `Rect(x, y, w, h)` 是**内容坐标**；`FigureScene.sync(..., margin)` 放置时统一加 `margin`。
- 导出按物理尺寸和 dpi 计算像素，`scene.render` 到 `QImage`/`QPdfWriter`；源区域是 `scene.content_rect()`（各面板/箭头外接框并集）。
- 序号和箭头文字都转成 `QPainterPath` 绘制，PDF 中为矢量轮廓，不依赖字体嵌入。
- 选择框、连接圆点、缩放手柄、连线预览都只画在视图层（`FigureView.drawForeground` / scene 临时 item），导出不包含。

## 5. 数据模型（`app/models.py`）

`Project`：`panels`、`arrows`、`shapes`（图形形状注记）、`layout`、`labels`、`border`、`caption`、`composed`（是否已组图，持久化到工程 JSON）。

`Panel` 关键字段：

- `path`、`caption`、`id`
- `width_px` / `height_px`：原图像素尺寸
- `break_before`、`label_override`、`show_label`
- `content_kind`（auto/chart/schematic/photo）、`detected_kind`
- `layout_weight`（字段保留，目前没有 UI）
- `manual_rect`：`[x, y, w, h]` mm，手动布局使用
- `aspect_locked`、`fit_mode`（contain/cover）
- `crop = [x, y, w, h]`：归一化裁剪矩形（0–1），非破坏性，原图不动；`aspect` 按裁剪后的有效像素计算

`ArrowSettings`：起止 panel id、起止边与边内位置 `from_t/to_t`（0–1）、走线、曲率、自动避让 `avoid_obstacles`、跨线隆起 `line_hop`/`hop_radius_mm`、颜色、线宽、虚线、箭头形状/大小、起点箭头、主文字内容 `label` 及全部文字样式（字体 `label_font_family`/字号/颜色/粗斜体/背景/边框/偏移），主文字位置 `label_placement`（free/center/above/below/start/end），以及副文字 `label_secondary` / `label_secondary_placement`（默认 `below`）/ `label_secondary_offset_x_mm` / `label_secondary_offset_y_mm`（与主文字共用样式，支持同时显示与多行换行）。旧工程没有 `from_t/to_t` 时按边中点 0.5 处理，没有 `label_font_family` 时默认 Times New Roman，没有 `label_secondary` 时默认空字符串。

`GraphicShape`：除 18 种原有形状外新增 `textbox`（默认无填充无边框、深色字）；新增 `label_align`（left/center/right，默认 `center`）与 `label_wrap`（默认 `True`），支持 `\n` 手动换行及按形状宽度中英文自动折行。

`GraphicShape`：`kind`（块箭头、矩形、圆角矩形、椭圆、三角形、菱形、六边形、平行四边形、圆柱、文档、括号、花括号）、`x/y/w/h`（内容坐标 mm）、`rotation`、`flip_h`、`fill_enabled/fill_color`、`border_color/border_width_pt/border_style`、`opacity`、`on_top`，以及文字字段（`label`、字体 `label_font_family`、位置、偏移、字号、颜色、自动对比色、粗斜体、背景、边框、是否随形状旋转）。它不绑定图片，不参与走线或避让。

`LayoutSettings`：画布宽（≤210 mm）、margin、gap、mode、max_per_row、auto/vertical 限高、grid 行/列/适配、`smart_guides`（默认开，旧工程缺省为开）。

工程 JSON 由 `Project.to_dict/from_dict` 生成，`_build` 会忽略未知字段、兼容缺省字段。`composed` 写入顶层；旧工程没有该字段时，回退到“图注齐全即视为已组图”。

图注规则（2026-12-03 起）：

- `Panel.caption` 可为空，不再作为自动组图门槛。
- `Project.caption_text()` 只拼接有内容的分图；空分图跳过，保留原序号缺口。
- 没有标题句、也没有任何分图图注时返回空字符串，不会输出孤立的 `Fig. 1.`。
- 只有标题句、分图全空时，输出标题-only 图注（如 `Fig. 1. Overview.`）。

## 6. 布局（`app/layout.py`）

- `effective_mode()`：mode=auto 时解析为 smart / vertical / content。
- `smart`：等高行动态规划，`max_per_row` 限制；支持 `break_before` 强制换行。
- `vertical`：每图一行居中，单图最大高 85 mm。
- `grid`：固定行列，contain/cover。
- `content`：通用内容感知。`content_capable` 要求至少一张示意图和图表；示意图纵横比 ≥3 视为横幅，退回 smart。最大图表 + 第一张示意图组成上带，其余图表分行；**每行等高，按纵横比分配宽度**。`content_order()` 给出空间阅读顺序。
- `manual`：直接读 `panel.manual_rect`；缺失的图按画布宽、图片比例放在已有内容下方。
- 自动规则：横向总高 ≤ auto_max_height 且最窄图 ≥28 mm 优先横向，否则纵向，都超限取更矮。

`content.py` 分类器：下采样后看白底比例、非白像素彩色比例、黑色文字/轴线比例。示意图规则保守：`dark<0.008 且 color>0.5`；可手动改。`panel_weight = sqrt(有效像素面积) × 类别系数`，用于内容布局选主图。

## 7. 画布交互（`app/canvas.py`）

`PanelItem`：绘制图片、虚线框、序号；`visual_rect()` 处理 contain 留白；`set_manual_geometry` 供手动拖动/缩放和动画使用；`_export_extent` 是导出外接框。

`ArrowItem`：按 panel id、边与边内位置 `t` 锚定；`app/arrow_router.py` 负责避让路由（端口候选、正交通道 A*、曲线圆角、无解时回退）；箭头 `z=10`、图片 `z=20`，线不会盖住图片。可点击（`shape()` 加宽命中区，含文字框）；选中时蓝色光晕；文字框支持样式；`refresh()` 供手动拖动/动画时逐帧更新。`set_anchor_override()` 供画布锚点拖动时实时预览。

`GraphicShapeItem`：18 种 QPainterPath 形状，填充/边框分别绘制；拖动/四角缩放/顶部旋转手柄，几何预览不写模型，松手后由 `shapeGeometryChanged` 写回并入撤销；默认 `z=25`，可切 `z=5` 到图片下层。选择框和手柄只画在视图层，导出不包含。

`FigureScene.sync()`：更新面板、重建箭头、同步图形形状、计算 content 并设 sceneRect；`refresh_arrows_for(panel_id)` 供拖动/动画使用。

`FigureView`：

- 缩放/适配；read_only 供预览窗口。
- 自动模式：面板拖到另一张图上交换顺序。
- 选中面板：四边中点画连接圆点；手动模式额外画四角方形缩放手柄。
- 手柄悬停：圆点/四角放大并填充蓝色，光标变手型/斜向缩放；状态栏给操作提示；按下有 active 效果。
- 从圆点拖到另一张图创建箭头（预览、高亮、Esc 取消、落点选边）。
- 单击箭头选中；选中后两端显示锚点圆环，拖动可沿边改变锚点位置（自动吸附 1 mm，过角自动换边）；双击箭头打开主窗口的内联文字编辑器；Delete 删除；Ctrl+Z/Ctrl+Shift+Z 发撤销/重做信号。锚点拖动结束发 `arrowAnchorChanged`，由主窗口写回 `from_side/from_t` 或 `to_side/to_t` 并入撤销。
- 手动模式：拖动面板自由移动；四角缩放，默认保持图片纵横比；智能对齐参考线（边/中心/等距/画布，1.1.0）+ 1 mm 网格兜底；Shift 约束轴；松手后主窗口解算重叠并动画。
- `animate_geometry`：180 ms OutCubic，逐帧更新面板与关联箭头。

### 7.1 避让路由与跨线隆起

- 端口：`from_side/to_side` 为 `auto` 时，路由器枚举四条边及边内候选位置（避开角点 0–20%/80–100%）；显式指定边后用 `from_t/to_t`。
- `arrow_router.route_arrow()` 把其他图片按线宽外扩 1.8 mm 以上作为障碍；直线优先直连，遇障碍或折线样式走坐标压缩网格上的正交 A*；曲线样式对折线做圆角（检查不穿障碍），能直连时用带曲率的二次曲线。
- 无解回退：先扩大 30 mm 搜索区域，仍无解则回退到最短候选线；由于箭头 `z=10`、图片 `z=20`，最坏情况是线藏在图片后，不会盖住图片。
- 跨线：`FigureScene.resolve_crossings()` 在每次 `sync` 和箭头刷新后重算所有箭头交点；跳过箭头端点附近，给后绘制的箭头插入半圆隆起（默认 2.0 mm），多交点 2 mm 内合并。隆起是路径的一部分，PNG/PDF 同样输出。
- 性能：端口候选先做廉价直连/L/Z 评分，只对前 6 组跑 A*；20 条箭头的整场景同步约 0.4 s，手动拖动只重算关联箭头。

## 8. 选择模型与检查器

统一选中：图片面板 / 线条箭头 / 图形形状三选一，三者互斥。

- 面板选中：左侧列表同步、右侧「当前图片」加载、箭头卡片清空。
- 箭头选中：清空面板/左侧选择，右侧箭头下拉框与样式/文字卡片同步。
- 右侧「箭头」仍保留“选起点/终点 → 添加箭头”的旧入口；画布新建箭头会回填下拉框。
- 「当前图片」包含：图注（可选）、另起一行、内容类型、显示自动序号、锁定纵横比、解锁适配（contain/cover）、覆盖序号、移除。
- 箭头卡片新增：起点/终点边内的位置滑杆（边选「自动」时置灰）、「自动避开图片」、「跨线隆起」、隆起大小，以及原有走线/曲率/颜色等。
- 「图形形状」卡片：按箭头/基础形状/科研符号分组点选添加；选中后调形状、宽高、旋转、翻转、填充开关/颜色、边框颜色/粗细/样式、不透明度、图层；文字内容、位置、偏移、字号、颜色、自动对比色、粗斜体、背景、文字边框、随形状旋转；删除按钮。
- 布局卡片：自动/横向/纵向/网格/手动五档，画布宽、间距、外边距、自动限高、每行上限、单图最大高、布局提示。
- 序号/虚线边框/箭头/箭头文字/图注/导出卡片齐全。

## 9. 手动布局、推挤与撤销

- 进入 manual 时，`MainWindow._on_settings("layout")` 若没有任何 manual_rect，就把当前 `self._rects` 写进每张图。若当时还是草稿（还没点「自动组图」），会先把工程标记为已组图再应用手动布局；否则手动模式不会生效，拖动后的推挤动画也不会出现。
- 拖动/缩放结束由 `manualEditFinished(panel_id, x, y, w, h)` 回到主窗口；`_on_manual_edit` 保存矩形、解算碰撞、记录撤销、动画到最终位置。
- 碰撞规则：以被移动图为首，其他图按工程顺序检查两两重叠；重叠就把后者移到前者下方 + gap，循环级联。**不是任意方向物理碰撞**。
- 撤销快照（`_snapshot_state`）是完整状态：`Project.to_dict()` + `composed` + `images/thumbs` 引用字典。覆盖属性面板修改、图注、边框、布局、图片导入/删除/排序、自动组图、手动几何、裁剪、箭头/形状增删改；属性修改通过 `Inspector.settingsWillChange` 在模型变化前拍快照，同对象同 section 的连续输入/滑杆在 0.8s 内合并为一步。上限 50 步。
- 画布顶部有「撤销/重做」按钮，画布内快捷键 Ctrl+Z / Ctrl+Shift+Z。
- 手动模式下画布宽度变化会按比例缩放所有 manual_rect（x/y/w/h 都缩放）。

## 10. 导出与工程

- PNG：300/600 dpi、可透明背景，按物理尺寸输出。
- PDF：矢量，页面尺寸 = 图形外接框。
- 图注不烧进图片；右侧/预览可复制，也可导出（文字）。图注为空时复制按钮置灰，主窗口的复制入口也会给出“没有可复制的图注”提示，不覆盖剪贴板。
- 保存工程：`*.figureproj` JSON + 同名 `_assets` 目录复制图片；加载时相对路径解析回工程目录。`composed` 随工程保存/载入，图注不全但已组图的工程不会被重新打回草稿。
- 保存/打开/新建会清空撤销栈；关闭有未保存提示。

## 11. 测试与验收

```bash
python -m compileall -q app tests main.py
python tests/run_all.py
```

`run_all.py` 会按顺序运行不依赖私有素材的测试；也可以单独运行：

```bash
python tests/logic_test.py
python tests/smoke_test.py
python tests/help_test.py
python tests/arrow_routing_test.py
python tests/graphic_arrow_test.py
```

- `help_test`：帮助章节、锚点、作者/仓库链接、F1 菜单和关于窗口。
- `regression_101_test`：1.0.1 修复回归——属性/图注/边框撤销、撤销后形状保留、中文字体路径、选中自动滚动、小屏与高 DPI 对话框尺寸。
- `graphic_arrow_test`：18 种形状路径、图标、添加、移动/缩放/旋转、属性、图层、撤销、删除、工程往返、导出。
- `arrow_routing_test`：端口坐标、避让路由不穿图、图片 z 高于箭头、画布锚点拖动写回、跨线隆起、工程往返。
- `caption_optional_test`：无图注可自动组图/预览/导出；部分图注只输出已填分图；标题-only；纯前缀不生成；空图注复制不覆盖剪贴板；`composed` 工程往返。
- `arrow_canvas_test`：圆点、拖线建箭头、选中、内联文字、Delete、撤销重做。
- `manual_layout_test`：手动拖动、推挤无重叠、锁/解锁缩放、箭头跟随、撤销、工程往返。
- `smart_alignment_test`：小数边吸附、中心、等距（中间/续接）、画布边与中线、Alt 绕过、开关、缩放（锁比/未锁）、参考线清除与导出隔离。
- `hover_test`：圆点/四角/面板体的命中、光标、状态提示。
- `crop_test`：自动裁白边、比例、裁剪后有效纵横比、手动锁比画框调整、撤销、工程往返。
- 截图产物都在 `scratch/`（已忽略）。
- 依赖本机 `picture/` 素材的旧演示脚本已移到 `scratch/legacy_demos/`，不进入公开仓库。

## 12. 已知边界 / 明确未做

- 自动/内容模式下画布拖拽仍是交换，不自动切手动；自由移动需显式切「手动」。
- 推挤按向下级联，不是任意方向物理碰撞。
- 手动模式删除图片不自动补位。
- 撤销栈上限 50 步；打开/新建/保存/导出会清空或跳过撤销历史；撤销恢复到旧状态时不会恢复“当前选中对象”。
- 无 TIFF 导出、无中文图注模板。
- exe 未签名，SmartScreen 可能提示未知发布者。
- 大图导入会在内存保留原图；目前不做降采样。
- 裁剪框支持整体拖动和四角缩放，没有边中点手柄；裁剪窗口为适配显示，无滚轮缩放。
- 自动裁白边是“非白像素外接框 + 0.8% 边距”的建议框，深色内容贴近白底时需人工确认。
- 部分分图未填图注时，图注会保留原序号缺口（如只出现 `(a)`、`(c)`），不自动重编号；工具只提示“已跳过”，不做占位。
- 箭头避让是自动选路，不保证完全符合人工审美；目前只有端点锚点可拖，没有中间控制点。
- 极端拥挤布局可能无路可走，箭头会从图片下方穿过（被图片遮挡），不会盖住图片。
- 箭头文字标签已拆成独立 `ArrowLabelItem`（z=26），不会被图片盖住；文字位置通过预设/偏移调整，尚不支持直接拖动文字框。
- 图形形状与线条箭头都只支持一个文字框，不支持同一对象上下各一条文字；也不支持多选或组合。
- 文字位置通过预设和偏移设置，尚未实现直接拖动文字框。
- 智能对齐只作用于图片面板；图形形状仍按 1 mm 网格自由摆放。
- 图形形状属性滑杆已进入撤销（同对象同 section 0.8s 内合并）；连续拖动结束前不会逐帧生成历史。

## 13. 手柄悬停与裁剪（已实现，2026-12-03）

### 13.1 手柄悬停反馈

- `FigureView` 有 `_hover_handle` / `_active_handle` 与 `handleHoverChanged(str)`；命中半径圆点 12 px、四角 11 px。
- 圆点 hover：半径 6.6、蓝色填充、半透明光晕；四角 hover：12 px 蓝底白边方块。
- 光标：圆点 PointingHand，四角按方向 SizeFDiag/SizeBDiag，手动面板体 OpenHand/ClosedHand。
- 状态栏提示：连线/缩放；离开、选中变化、开始拖动/连线时清除。
- 只在视图层绘制，导出不包含。

### 13.2 非破坏性逐图裁剪

- `Panel.crop` 归一化；`aspect`、`effective_width_px/height_px`、`content.panel_weight` 都按裁剪后计算。
- `PanelItem` 从原图 source rect 绘制，fill/contain/cover 都基于裁剪。
- 「当前图片」→「裁剪…」打开 `CropDialog`：
  - 暗背景、框外压暗、三分线、四角手柄、整体拖动；
  - 自由/原始/1:1/4:3/16:9；
  - 实时显示裁剪像素与比例；
  - 重置原图、自动裁白边、取消/应用。
- 应用后自动/内容模式重排；手动模式锁定纵横比时按新比例调整画框高度并推挤动画；解锁则保持画框、改变内部适配。
- 裁剪进入撤销快照（`crops`），撤销同时恢复裁剪和画框；工程 JSON 保存 crop；载入时重新分析裁剪图的内容类型。
- 自动裁白边：缩略图找非白外接框，加 0.8% 边距；不自动应用。

## 14. 开发注意事项

- 所有坐标 mm；不要在画布代码里混入像素尺寸。
- 箭头锚定 panel id + side，绝不能存绝对坐标。
- 预览与导出共用 scene；不要为导出单独实现一套排版。
- 任何改动先跑第 11 节测试，再重新打包 exe。
- `scratch/` 是临时区；交付清理时只清理这里，保留 `dist/`、源码和 assets。
- 用户偏好：Apple 风格、工具内闭环预览、通用性（不针对个别图片写死）、Windows 无黑窗。

## 15. 图注可选（2026-12-03 变更）

原先“所有分图必须填写图注才能自动组图”的硬门槛已移除。现在：

| 标题句 | 分图图注 | 自动组图 | 生成图注 |
|---|---|---|---|
| 空 | 全空 | 可以 | 空字符串（不生成） |
| 空 | 部分填写 | 可以 | 只列已填分图，空图跳过 |
| 非空 | 全空 | 可以 | `Fig. 1. 标题。` |
| 非空 | 部分/全部 | 可以 | 标题 + 已填分图 |

实现要点：

- `_refresh_gate`：自动组图只要求有图片；预览/导出只要求 `composed`，不再看 `captions_complete`。顶部状态改为信息色“图注 3/5（可选）”，全填完才显示绿色“图注齐全”。
- `auto_compose`：不再弹“图注未完整”；组图后状态栏提示跳过了多少张未填图注。
- `caption_text`：纯前缀不生成；标题-only 生成；空分图跳过并保留序号缺口。
- 预览：空图注时图注框显示占位提示，复制按钮置灰；`copy_caption` 遇到空内容只给状态提示，不清空剪贴板。
- 左侧列表：未填状态改为灰色“未填图注（可选）”，不再用阻塞感的橙色“待填图注”。
- 工程：`Project.composed` 持久化，`_write_project` 保存前同步；载入旧工程无该字段时回退到 `captions_complete`。
- 手动模式：从草稿直接切「手动」会先把工程视为已组图，再应用手动布局；避免未点「自动组图」时手动模式被 stack 布局覆盖、推挤动画不触发。
- 测试：`tests/caption_optional_test.py` 覆盖上述规则；`logic_test` 中旧的“无图注禁用自动组图”断言已改为“无图注可自动组图，但未组图时预览禁用”。

## 16. 箭头避让、任意锚点与跨线隆起（2026-12-03）

### 16.1 端口模型

- `ArrowSettings.from_side/to_side`：`auto | left | right | top | bottom`
- `ArrowSettings.from_t/to_t`：0–1；显式边时使用，`auto` 时由路由器选
- 画布选中箭头后出现两端锚点圆环；拖动沿边移动、1 mm 吸附、过角换边；松手写回 `side/t` 并入撤销
- 右侧箭头卡片提供边下拉 + 位置滑杆；边为“自动”时滑杆置灰
- 旧工程无 `t` 时默认 0.5；图片缩放时 `t` 保持相对位置

### 16.2 路由与层级

- `app/arrow_router.py`：`route_arrow()` 返回折线、实际起止边/位置；`nearest_anchor()` 供画布锚点拖动
- 障碍 = 其他图片视觉矩形按线宽外扩；排除起止图片
- 直线：无遮挡直连；有遮挡走正交 A*（端口候选先做直连/L/Z 廉价评分，取前 6 组跑 A*）
- 折线：总是走正交 A*（保证折线形态）
- 曲线：可直连时用二次曲线并选不穿图的法线方向；绕行时对折线做圆角（4/3/2/1 mm 逐级尝试）
- 无解：扩大 30 mm 再试，仍无解回退最短候选线；图片 `z=20`、箭头 `z=10`，线藏在图片后
- 跨线：`FigureScene.resolve_crossings()` 在 sync / refresh 后重算；后绘制箭头获得隆起，默认半径 2.0 mm；端点 3 mm 内跳过；多交点 2 mm 内合并；隆起进入 `QPainterPath`，导出一致
- 新增工程字段：`from_t/to_t`、`avoid_obstacles`、`line_hop`、`hop_radius_mm`；旧工程默认 0.5 / 开 / 开 / 2.0 mm

### 16.3 测试与截图

- `tests/arrow_routing_test.py`：端口数学、三种样式避让不穿图、z 序、锚点拖动写回与撤销、跨线隆起、工程往返
- 截图：`scratch/arrow_routing.png`、`scratch/arrow_anchor.png`、`scratch/arrow_hop.png`、`scratch/arrow_inspector_v2.png`

## 17. 图形形状与对象文字（2026-12-04）

### 17.1 形状与数据

- `Project.shapes` + `GraphicShape`，与线条箭头完全分离：不绑定 panel，不做路由/避让/跨线。
- 18 种形状：7 种块箭头 + 矩形、圆角矩形、圆/椭圆、三角形、菱形、六边形、平行四边形、圆柱体、文档、方括号、花括号；路径在 `app/graphic_arrows.py` 用 QPainterPath 生成（弧形/循环/花括号用中心线 + `QPainterPathStroker`）。
- 可调：`kind`、`x/y/w/h`（内容坐标 mm）、`rotation`、`flip_h`、填充开关/颜色、边框颜色/粗细/样式、`opacity`、`on_top`。
- 文字：内容、内部/上方/下方/左右/自由位置、X/Y 偏移、字号、颜色/自动对比色、粗斜体、背景、文字边框、是否随形状旋转。

### 17.2 画布交互

- 右侧「图形形状」卡片点图标添加，默认落在视口中心并做 4 mm 级联偏移；「插入」菜单同样可添加。
- 选中后：拖动移动、四角缩放（Shift 保持比例，1 mm 吸附）、顶部圆手柄旋转；Delete 删除；Esc 取消拖动。
- 线条箭头文字位置新增预设：自由/线上居中/线上方/线下方/起点附近/终点附近；文字绘制在独立的上层标签 item，避免被图片盖住。
- 悬停四角变斜向缩放光标、悬停旋转手柄变十字光标，并显示蓝色光晕；`viewportEvent` 在 `QGraphicsView` 处理后再次应用手柄光标，避免被图形自身光标覆盖。
- 缩放使用旋转后的固定对角锚点计算，旋转图形仍保持对角点不动。
- 选择模型扩展为图片 / 线条箭头 / 图形形状三选一；三者互斥。
- 图形形状文字支持内部/上方/下方/左侧/右侧/自由；默认自动选择黑白对比色，也可手动指定。线条箭头文字支持自由/线上/上方/下方/起点/终点，并绘制在独立的上层标签 item，避免被图片盖住。
- 默认 `z=25` 在图片上层；关掉「在图片上层」后 `z=5`，可藏在图片后。
- 图形形状与箭头属性都在全量撤销快照中；文字字体存于 `GraphicShape.label_font_family` / `ArrowSettings.label_font_family`，默认 Times New Roman，旧工程自动兼容。

### 17.3 测试与截图

- `tests/graphic_arrow_test.py`：18 种路径与图标、添加、移动/缩放/旋转、属性、文字、边框样式、图层、撤销、删除、工程往返、PNG 导出
- 截图：`scratch/graphic_arrows.png`、`scratch/graphic_arrow_inspector.png`、`scratch/graphic_arrow_rotate.png`

## 18. 1.0.1 学生端修复

- 撤销：`_snapshot_state` / `_restore_state` 改为完整工程快照；`_push_undo(snapshot, tag, coalesce)` 支持 0.8s 合并；`_on_settings_will_change` 在属性变化前取快照。回归测试见 `tests/regression_101_test.py`。
- 属性定位：`Inspector.select_shape/select_arrow/set_selected_panel` 增加 `reveal` 参数；`_reveal_section` 用 `QTimer.singleShot(0)` 滚动到对应卡片；仅用户选择时触发，`_resync` 不触发。
- 小屏：`theme.available_size()` 读取 `QScreen.availableGeometry()`；主窗口与 Help/About/Preview/Crop 按可用尺寸收缩；主窗口宽度 < 1150 时进入紧凑工具条（撤销/重做变箭头、隐藏缩放百分比、按钮改“适应”），空状态提示自动换行。
- 字体：`graphic_arrows.annotation_font` 使用 `QFont.setFamilies` 附加微软雅黑/宋体回退；箭头、形状、内联编辑共用；面板序号保持固定 Times New Roman。

## 19. 图片智能对齐（1.1.0）

- 设置：`LayoutSettings.smart_guides`（默认开），布局卡片“智能对齐”开关；`FigureView.set_smart_guides` 同步；旧工程缺省为开。
- 吸附逻辑在 `app/canvas.py`：`_snap_move` / `_snap_resize` 接收原始内容坐标（mm），返回吸附后的坐标；`_collect_move_x/y` 生成边线、中心、画布和等间距候选；`_spacing_x/y_choices` 用同一行/列中相邻图片的既有间距生成等距候选。
- 优先级用 `distance + 0.35 * priority` 评分（等距 0、对象 1、画布 2），阈值按屏幕 6 px 换算，夹在 0.8–2.5 mm；命中后 2 倍阈值内保持吸附（`state["snap_x"]/["snap_y"]` 做迟滞）。
- 对齐优先于 1 mm 网格：有对齐候选时精确落到小数坐标，否则该轴取整；`Alt` 临时关闭全部吸附。
- 移动与缩放都会检查与其它图片是否重叠，重叠的候选不生效，避免松手推挤后对齐被破坏。缩放只吸附真正移动过的活动边（`start_edge_x/y`），锁纵横比时固定对角锚点并保持比例。
- 参考线：`_AlignGuide`（边/中心/画布）与 `_SpacingGuide`（等间距箭头 + `x.x mm` 标签）只存在 `FigureView` 内，由 `_draw_align_guides` 画在 `drawForeground` 的视图坐标层；不进入 scene，不导出，不存档。拖动结束/取消/切换模式/关闭开关时清空。
- 测试：`tests/smart_alignment_test.py` 覆盖小数边吸附、中心对齐、等距（中间/续接）、画布边与中线、Alt、开关、缩放（锁比/未锁）、参考线清除与导出隔离。

## 20. 仓库规范与发布流程

### 20.1 社区文件

- `README.md` / `README.en.md`：功能、下载、源码运行、测试、已知限制与文档入口。
- `LICENSE`：MIT。
- `CONTRIBUTING.md`：开发环境、代码约定、测试与 PR 要求。
- `CODE_OF_CONDUCT.md`：Contributor Covenant 2.1 行为准则。
- `SECURITY.md`：漏洞报告流程与支持版本。
- `SUPPORT.md`：使用问题、功能建议与支持范围。
- `CITATION.cff`：软件引用元数据。
- `CHANGELOG.md`：Keep a Changelog 格式版本记录。
- `.github/ISSUE_TEMPLATE/`：Bug 报告、功能建议、联系入口；`.github/pull_request_template.md`：PR 检查清单。
- `.github/CODEOWNERS`：默认维护者；`.github/dependabot.yml`：pip 与 GitHub Actions 月度更新。
- `.github/workflows/build-windows.yml`：手动触发或推送 `v*` tag 时运行测试、构建 exe、上传产物并创建 Release。

### 20.2 发布新版本

1. 确认 `main` 工作区干净，运行 `python -m compileall -q app tests main.py` 和 `python tests/run_all.py`。
2. 同步版本号：`app/version.py`、`version_info.txt`、`CITATION.cff`、`docs/USER_GUIDE.md`、`app/help_dialog.py` 日期、`CHANGELOG.md`。
3. 更新 `README*`、用户手册、开发文档与应用内帮助中受影响的说明和截图。
4. 本地构建并启动验证：`python -m PyInstaller --noconfirm --clean FigureStudio.spec`；如需更新桌面分发包，复制 `dist/FigureStudio.exe`。
5. 提交并推送 `main`，然后推送 tag：`git tag vX.Y.Z && git push origin vX.Y.Z`。
6. 等待 GitHub Actions 成功；确认 Release 资产包含 `FigureStudio.exe`，补传 `FigureStudio.exe.sha256`，并把 Release 标题与说明整理成用户可读版本。
7. 发布后核对 README 徽章、下载链接与文档中的版本号。

### 20.3 版本号口径

- 修复兼容性问题：patch（如 1.0.1）。
- 新增向后兼容的用户功能：minor（如 1.1.0 智能对齐）。
- 不兼容的数据结构或行为变更：major。
- `.figureproj` 新增字段必须有默认值；旧工程缺字段时保持原行为。
