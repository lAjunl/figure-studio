<p align="center">
  <img src="assets/figure_studio_icon.png" width="96" alt="Figure Studio icon">
</p>

<h1 align="center">Figure Studio</h1>

<p align="center">
  把多张科研图片，排成一张可以直接投稿的组图。
</p>

<p align="center">
  <a href="https://github.com/lAjunl/figure-studio/releases/latest"><img src="https://img.shields.io/github/v/release/lAjunl/figure-studio?display_name=release&style=flat-square&color=0071E3" alt="Latest release"></a>
  <a href="https://github.com/lAjunl/figure-studio/actions/workflows/build-windows.yml"><img src="https://github.com/lAjunl/figure-studio/actions/workflows/build-windows.yml/badge.svg" alt="Build"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/lAjunl/figure-studio?style=flat-square" alt="MIT License"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/platform-Windows%2010%2F11-0071E3?style=flat-square&logo=windows" alt="Windows 10/11">
</p>

<p align="center">
  <a href="#下载">下载</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="docs/USER_GUIDE.md">使用手册</a> ·
  <a href="docs/DEVELOPMENT.md">技术文档</a> ·
  <a href="#从源码运行">从源码运行</a> ·
  <a href="CHANGELOG.md">更新日志</a>
</p>

![Figure Studio 主界面](docs/images/main-window.png)

Figure Studio 是一个面向科研论文的 Windows 桌面组图工具。导入多张图片后，它会按纵横比自动做等高行排版，添加 (a)(b) 分图序号、可选虚线边框、双文字与手动拐点箭头、局部放大引出框、显微标尺、独立文本框与图形注记，并按模板拼接英文或中文论文图注，最终导出 PNG、TIFF、PDF 或 SVG。所有尺寸使用毫米，画布宽度上限为 A4 宽度 210 mm。

## 下载

到 [Releases](https://github.com/lAjunl/figure-studio/releases/latest) 下载最新的 `FigureStudio.exe`。这是单文件、无控制台的 Windows 程序，目标机器不需要安装 Python。

- 支持 Windows 10 / 11（64 位）。
- 首次启动会解压到临时目录，比源码运行慢几秒。
- 程序未做代码签名，SmartScreen 可能提示“未知发布者”。确认文件来自本项目 Releases 后，选择“更多信息 → 仍要运行”。
- Release 同时提供 `FigureStudio.exe.sha256`，可用 `certutil -hashfile FigureStudio.exe SHA256` 校验。

## 快速开始

1. **导入图片**：点“导入图片”、拖入窗口，或按 `Ctrl+I`。支持 PNG、JPG、TIFF、WebP、BMP。
2. **填写图注（可选）**：在左侧选中图片，右侧填写英文分图图注；留空会自动跳过。
3. **自动组图**：点“自动组图”。工具会按纵横比做等高行排版，并在检测到示意图时优先组成“大图 + 示意图”的主图带。
4. **微调**：在右侧调整画布宽度、间距、序号和边框；需要自由摆放时切到“手动”，直接在画布上拖动、缩放。
5. **预览与导出**：点“预览”检查整体效果，再导出 PNG / PDF。按 `Ctrl+S` 保存 `.figureproj` 工程。

完整操作说明见 [docs/USER_GUIDE.md](docs/USER_GUIDE.md)，也可以在软件内按 `F1` 打开“使用帮助”。

## 功能

- **五种排版**：自动（内容感知）、横向、纵向、网格、手动。
- **自动排版**：等高行、按纵横比分配行内宽度；识别示意图并组成主图带；尽量压在一页内。
- **手动排版**：画布拖动、四角缩放、纵横比锁、1 mm 吸附、重叠推挤动画、**允许重叠（画中画插图 Inset）**、一键从自动排版转为手动微调、撤销/重做。
- **智能对齐与微调**：拖动图片或形状时显示蓝色参考线与毫米间距标记（`Alt` 临时关闭）；方向键微调（`1 mm` / `Shift 5 mm` / `Alt 0.2 mm`）；`Space + 左键` 或中键平滑平移画布。
- **图片处理**：8 手柄（四角 + 四边中点）非破坏性裁剪、自动裁白边、比例预设、内容类型覆盖、大图画布代理加速（导出保持原图全分辨率）。
- **分图序号**：Times New Roman，支持**图内四角的左上/右上/左下/右下、图外上方/左侧（Nature 风格）**、可选**圆角底色角标**（适配暗场电镜/荧光图）、单图位置与文本覆盖。
- **边框**：可选虚线边框，可调线宽、颜色、内边距。
- **箭头与局部放大引出框**：画布拖线或右侧添加；直线/曲线/折线与**局部放大引出框（ROI Callout）**；自动避开图片、**右键添加/拖拽手动拐点（Waypoints）**、跨线隆起；支持上下同时添加多行文字并可直接在画布双击编辑或拖动偏移。
- **文本框、显微标尺与图形形状**：独立无边框**文本框**、带端帽开关的**显微标尺（Scale Bar，如 `50 μm`）** 及 18 种科研常用形状；双击画布图形直接原位多行输入，支持中英文自动折行与对齐。
- **右侧三页签检查器**：顶部固定 `排版` / `标注` / `导出`，卡片支持折叠/展开，未选中对象自动隐藏冗余属性，选中画布对象自动跳转并展开。
- **多选与批量排列**：画布空白处左键拖拽框选，`Ctrl`/`Shift` 单击加减选；支持整体拖动、批量删除、右键或「编辑 → 排列对齐」做六向对齐与横向/纵向等距分布；`Ctrl+C` / `Ctrl+V` / `Ctrl+D` 复制粘贴与创建副本。
- **剪贴板与工程体验**：`Ctrl+V` 粘贴剪贴板图片导入；复制图片到剪贴板；`Ctrl+O` 与拖入 `.figureproj` 打开工程；自动保存与崩溃恢复；保存时自动清理 `_assets` 孤立素材。
- **撤销/重做**：覆盖属性修改、图注、边框、布局、图片增删与排序；连续文字输入和滑杆拖动自动合并为一次撤销。
- **图注**：支持 **英文期刊 (`Fig. 1.`)** 与 **中文论文 (`图 1`)** 模板一键切换；可选分图图注、前缀、标题句、分隔符、结尾句号；空图注跳过并保留序号缺口。
- **导出**：PNG（可选 dpi、透明背景）、TIFF、矢量 PDF、**矢量 SVG**；提供单栏/1.5 栏/双栏 × 300/600 dpi 期刊预设；精确墨迹边界裁切，预览与导出共用同一场景。
- **工程**：`.figureproj` + `_assets` 图片归档，换机器可继续编辑。

### 图形形状

![图形形状与文字](docs/images/shapes.png)

### 智能对齐

![图片智能对齐与等间距参考线](docs/images/smart-guides.png)

### 使用帮助与关于

<p>
  <img src="docs/images/help.png" width="49%" alt="使用帮助">
  <img src="docs/images/about.png" width="49%" alt="关于 Figure Studio">
</p>

## 从源码运行

需要 Python 3.10+ 和 PySide6。

```bash
git clone https://github.com/lAjunl/figure-studio.git
cd figure-studio
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

也可以双击 `start_silent.vbs`，用 `pythonw` 启动，不出现黑色控制台窗口。

### 打包为 exe

```bash
pip install -r requirements-dev.txt
python -m PyInstaller --noconfirm --clean FigureStudio.spec
```

或双击 `build_exe.bat`。产物为 `dist\FigureStudio.exe`：单文件、无控制台，图标、SVG 图标和 Qt 图片插件已随包附带。

## 项目结构

```text
figure-studio/
├─ app/                   应用代码
│  ├─ main_window.py      主窗口、菜单、项目管理
│  ├─ canvas.py           画布、图片/箭头/形状图元与交互
│  ├─ layout.py           五种布局与内容感知排版
│  ├─ arrow_router.py     箭头避让路由
│  ├─ graphic_arrows.py   18 种图形形状与文字
│  ├─ inspector.py        右侧设置面板
│  ├─ preview.py          预览窗口
│  ├─ help_dialog.py      使用帮助与关于
│  ├─ exporter.py         PNG / PDF 导出
│  ├─ project_io.py       .figureproj 读写与图片归档
│  └─ theme.py            颜色、QSS、图标
├─ assets/                图标与 SVG
├─ docs/                  用户手册、技术文档、截图
├─ tests/                 自动化测试与视觉验收脚本
├─ .github/               Issue/PR 模板、CODEOWNERS、Dependabot、CI 工作流
├─ main.py                入口
├─ FigureStudio.spec      PyInstaller 配置
└─ build_exe.bat          一键打包
```

## 测试

测试使用合成图片，不依赖私有素材：

```bash
pip install -r requirements-dev.txt
python tests/run_all.py
```

也可以单独运行某个脚本，例如：

```bash
python tests/smoke_test.py
python tests/arrow_routing_test.py
python tests/graphic_arrow_test.py
python tests/help_test.py
```

视觉验收截图会写入 `scratch/`（已在 `.gitignore` 中忽略）。

## 设计口径

- 画布与所有尺寸使用毫米；导出按物理尺寸与 dpi 计算像素。
- 图内序号固定 Times New Roman；箭头和形状文字可选 Times New Roman / Arial / 微软雅黑 / 黑体 / 宋体；界面字体使用 Segoe UI / Microsoft YaHei UI。
- 图注不烧进图片，按期刊要求单独复制或导出。
- 箭头线在图片下层，避免遮挡图片内容；箭头文字单独绘制在图片上层。
- 智能参考线只画在画布视图的前景层，不进入 scene、不导出、不写入工程；对齐优先于 1 mm 网格，阈值按屏幕像素换算并带迟滞。
- 预览与导出共用同一个 `QGraphicsScene`，避免“预览正常、导出错位”。
- 画布高度不限，导出自动裁切到图形外接框。

## 已知限制

- PDF 中的序号是矢量路径，不是可选中文字；这是为了保证跨机器字形一致。
- 导出按图形外接框裁切；外边距或边框外扩过大时，成品会略宽于画布设定值。
- 手动模式的碰撞按“向下级联”解算，不是任意方向的物理碰撞。
- 智能对齐只作用于图片；图形形状仍按 1 mm 网格自由摆放。
- 箭头避让不保证符合人工审美，也没有可拖动的中间控制点；极端拥挤时会从图片后方穿过。
- 线条箭头和图形形状各支持一个单行文字框，文字框暂不能直接拖动；暂不支持多选/组合。
- 暂未提供 TIFF 导出和中文图注模板。
- exe 未签名，SmartScreen 可能首次拦截。

## 支持与文档

- [使用手册](docs/USER_GUIDE.md)：完整操作说明
- [技术文档](docs/DEVELOPMENT.md)：架构、数据模型、画布交互、测试与发布流程
- [支持说明](SUPPORT.md)：提问、报告问题与支持范围
- [更新日志](CHANGELOG.md)：版本变化
- [安全策略](SECURITY.md)：如何私下报告安全问题
- [行为准则](CODE_OF_CONDUCT.md)：社区交流规范

## 参与贡献

欢迎提交 Issue 和 Pull Request。开始之前请阅读 [CONTRIBUTING.md](CONTRIBUTING.md)；安全问题请按 [SECURITY.md](SECURITY.md) 私下报告；社区行为规范见 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。

如果这个工具对你有帮助，欢迎在 GitHub 上点一个 Star，方便后续找到更新。

## 引用

如果 Figure Studio 对你的论文或工作有帮助，可以按 [CITATION.cff](CITATION.cff) 引用本项目。也欢迎在 GitHub 上点一个 Star，方便后续找到更新。

## 许可证

本项目使用 [MIT License](LICENSE)。

## 作者

**lAjunl** · [GitHub](https://github.com/lAjunl)

项目主页：<https://github.com/lAjunl/figure-studio>  
问题反馈：<https://github.com/lAjunl/figure-studio/issues>  
版本更新：<https://github.com/lAjunl/figure-studio/releases>
