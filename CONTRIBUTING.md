# 参与贡献

感谢你愿意改进 Figure Studio。这个项目面向科研组图，改动会直接影响用户导出的投稿图片，所以请在提交前尽量附上可复现的步骤和截图。

## 开始之前

- 小修复、文档修正、测试补充可以直接提 Pull Request。
- 新功能、交互变更、数据结构变更，请先开 Issue 说明使用场景和方案，避免做完后方向不一致。
- 请勿在 Issue、测试或截图中上传未发表的论文图片、个人数据或敏感材料。测试请使用 `tests/smoke_test.py` 生成的合成图片。
- 提交代码即表示同意以本项目的 [MIT License](LICENSE) 授权。

## 开发环境

```bash
git clone https://github.com/lAjunl/figure-studio.git
cd figure-studio
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
python main.py
```

要求 Python 3.10+。开发与打包目前在 Windows 11、Python 3.13、PySide6 6.12 上验证。

## 代码结构

| 路径 | 内容 |
| --- | --- |
| `app/models.py` | 数据模型与工程序列化 |
| `app/layout.py` | 五种布局与内容感知规则 |
| `app/canvas.py` | 画布、图元、拖拽/缩放/旋转/箭头交互 |
| `app/arrow_router.py` | 箭头避让路由 |
| `app/graphic_arrows.py` | 文本框、显微标尺 + 18 种图形形状、多行自动折行文字与图元 |
| `app/inspector.py` | 右侧三页签设置面板（排版 / 标注 / 导出） |
| `app/main_window.py` | 主窗口、菜单、工程、撤销与导出流程 |
| `app/help_dialog.py` | 使用帮助与关于窗口 |
| `app/exporter.py` | PNG / TIFF / PDF / SVG 导出与剪贴板渲染 |
| `app/project_io.py` | `.figureproj` 读写、图片归档与孤立素材清理 |
| `app/theme.py` | 设计 token、QSS、图标与屏幕尺寸辅助 |
| `app/version.py` | 版本、作者与仓库链接的单一来源 |
| `tests/` | 自包含测试与视觉验收脚本 |

更细的架构说明见 [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)。

## 代码约定

- 使用 Python 3.10+ 语法，保持类型标注；Qt 槽函数可以不加。
- 场景坐标统一使用毫米（`float`），像素只出现在渲染和裁剪边界。
- 不要把颜色、字体、尺寸散落在各处；优先使用 `app/theme.py` 的 token。
- 新增用户可见文字使用中文；序号和导出图注使用英文 / Times New Roman。
- 修改布局、路由或导出时，优先保证“预览与导出共用同一个 scene”的约束。
- 画布装饰（选择框、手柄、连线预览、智能参考线）只画在 `FigureView` 的视图层，不要放进 scene，避免进入导出。
- 智能对齐：图片面板吸附到其他图片/等距/画布（排除重叠候选），图形形状/文本框吸附到其他形状/画布（忽略图片边缘干扰）；对齐优先于 1 mm 网格。
- 不要提交 `scratch/`、`dist/`、`build/`、`__pycache__/` 或用户工程文件。
- 提交信息建议使用 Conventional Commits：`feat: ...`、`fix: ...`、`docs: ...`、`test: ...`。

## 测试

运行全部自包含测试：

```bash
python tests/run_all.py
```

单独运行：

```bash
python tests/smoke_test.py
python tests/arrow_routing_test.py
python tests/graphic_arrow_test.py
python tests/smart_alignment_test.py
python tests/annotations_120_test.py
python tests/multi_select_130_test.py
python tests/refinements_140_test.py
python tests/advanced_150_test.py
python tests/help_test.py
```

测试会生成 `scratch/` 下的截图和工程文件，这些不会进入仓库。涉及私有图片的旧演示脚本放在 `scratch/legacy_demos/`，不属于公开测试集。

## Pull Request

请在 PR 描述里写清楚：

1. 改动解决了什么问题，用户会看到什么变化。
2. 复现或验证步骤。
3. 涉及的平台、Python / PySide6 版本。
4. 是否有界面变化；如果有，附上修改前后截图。
5. 已运行的测试命令和结果。

PR 模板会自动带上检查清单。维护者可能会请你在合并前补测试或调整交互。

## 文档

用户可见行为变化时，请同步更新：

- `README.md` / `README.en.md`
- `docs/USER_GUIDE.md`
- `docs/DEVELOPMENT.md`（涉及架构、数据模型、画布交互或测试方式时）
- `app/help_dialog.py` 中的帮助内容
- `CHANGELOG.md`
- `app/version.py` / `version_info.txt` / `CITATION.cff`（发布新版本时）

## 行为规范

参与本项目即表示同意遵守 [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)。技术分歧可以直接讨论，但请针对问题，不针对个人。

## 安全问题

请勿在公开 Issue 中披露安全漏洞。按 [SECURITY.md](SECURITY.md) 私下报告。一般使用问题、环境问题和功能建议请先看 [SUPPORT.md](SUPPORT.md)。
