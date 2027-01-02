"""In-app help and about dialogs."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog, QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QTextBrowser, QVBoxLayout, QWidget,
)

from . import theme
from .version import (
    APP_DESCRIPTION, APP_NAME, APP_TAGLINE, APP_VERSION, AUTHOR, AUTHOR_URL,
    COPYRIGHT, ISSUES_URL, LICENSE_NAME, REPO_URL, RELEASES_URL,
)
from .widgets import PillLabel, make_button


HELP_CSS = """
body {
    font-family: "Segoe UI", "Microsoft YaHei UI", sans-serif;
    font-size: 10pt;
    color: #1D1D1F;
    line-height: 1.65;
}
h1 {
    font-size: 19pt;
    font-weight: 700;
    color: #1D1D1F;
    margin: 0 0 4px 0;
}
h2 {
    font-size: 14pt;
    font-weight: 700;
    color: #1D1D1F;
    margin: 26px 0 8px 0;
    padding-bottom: 5px;
    border-bottom: 1px solid #E5E5EA;
}
h3 {
    font-size: 11pt;
    font-weight: 600;
    color: #1D1D1F;
    margin: 16px 0 4px 0;
}
p { margin: 6px 0; }
ul, ol { margin: 6px 0 8px 0; }
li { margin: 3px 0; }
a { color: #0071E3; text-decoration: none; }
code {
    font-family: "Cascadia Mono", Consolas, monospace;
    font-size: 9pt;
    background: #F5F5F7;
    border: 1px solid #E5E5EA;
    border-radius: 4px;
    padding: 1px 4px;
    color: #1D1D1F;
}
.note {
    background: #F2F8FF;
    border-left: 3px solid #0071E3;
    padding: 9px 12px;
    margin: 10px 0;
}
.warn {
    background: #FFF8EC;
    border-left: 3px solid #FF9500;
    padding: 9px 12px;
    margin: 10px 0;
}
.muted { color: #6E6E73; font-size: 9pt; }
table { border-collapse: collapse; width: 100%; margin: 8px 0 12px 0; }
th {
    text-align: left;
    font-size: 9pt;
    color: #6E6E73;
    font-weight: 600;
    padding: 5px 8px;
    border-bottom: 1px solid #D2D2D7;
}
td {
    padding: 6px 8px;
    border-bottom: 1px solid #EFEFF2;
    vertical-align: top;
}
td.key { width: 150px; white-space: nowrap; }
"""


HELP_SECTIONS: list[tuple[str, str, str]] = [
    (
        "quick-start",
        "快速开始",
        """
        <p>Figure Studio 把“导入图片 → 排版 → 加注 → 导出”放在同一个窗口里。
        第一次使用，按下面五步就能得到一张完整组图。</p>
        <ol>
          <li><b>导入图片</b>：点左上角「导入图片」，或把图片直接拖进窗口，也可以按
          <code>Ctrl+I</code>。支持 PNG、JPG、TIFF、WebP、BMP。</li>
          <li><b>填写图注（可选）</b>：在左侧选中图片，右侧「当前图片」里填写英文分图图注。
          不填也能组图，只是最终图注里会跳过这一张。</li>
          <li><b>自动组图</b>：点工具栏「自动组图」。工具会按纵横比做等高行排版；
          如果检测到示意图，会优先组成“大图 + 示意图”的上方主图带。</li>
          <li><b>微调</b>：在右侧改画布宽度、间距、序号、边框；需要自由摆放时切到「手动」，
          直接在画布上拖动和缩放。</li>
          <li><b>预览与导出</b>：点「预览」检查整体效果，再导出 PNG 或 PDF。
          工程用 <code>Ctrl+S</code> 保存为 <code>.figureproj</code>。</li>
        </ol>
        <div class="note"><b>先看结果再调参数。</b> 自动排版不是一次就完美，
        通常先生成、再看预览、最后微调间距和单图尺寸，比一开始逐项设置更快。</div>
        """,
    ),
    (
        "workspace",
        "界面导航",
        """
        <p>主窗口分成四个区域，所有操作都围绕它们展开。</p>
        <table>
          <tr><th>区域</th><th>作用</th></tr>
          <tr><td><b>左侧图片列表</b></td><td>导入、排序、删除、查看每张图的缩略图和序号。
          拖动行可以调整顺序；行尾的删除按钮只删除当前图片。</td></tr>
          <tr><td><b>中间画布</b></td><td>查看排版结果，选择图片、箭头或图形形状。
          滚轮缩放，空白处拖动平移；顶部有适应宽度、放大、缩小。</td></tr>
          <tr><td><b>右侧检查器</b></td><td>上下文设置。选中图片时显示图片与裁剪；
          选中箭头时显示走线与文字；选中图形形状时显示形状属性。</td></tr>
          <tr><td><b>底部状态栏</b></td><td>显示当前操作提示、手柄说明和保存状态。</td></tr>
        </table>
        <p>顶部工具栏还提供撤销、重做、预览和导出。菜单栏的「插入」可以直接添加箭头与图形形状；
        「帮助」里有本指南和关于窗口。</p>
        """,
    ),
    (
        "import",
        "导入与图片管理",
        """
        <h3>导入</h3>
        <p>支持按钮、拖拽、<code>Ctrl+I</code> 三种方式；一次可以选多张。导入后会自动读取像素尺寸，
        并在左侧生成缩略图。图片文件不会被修改，工程只记录路径与排版参数。</p>
        <h3>排序与删除</h3>
        <p>在左侧列表拖动行可以改变顺序，画布会立即重排。删除单张图片有三种入口：
        行尾删除按钮、列表卡片顶部的删除选中项、右键菜单。删除前会确认。</p>
        <h3>内容类型</h3>
        <p>工具会把“大色块、几乎没有黑色文字或坐标轴墨迹”的图判为示意图，用于内容感知排版。
        自动判断不一定准确；选中图片后，可在「当前图片」里把内容类型改为
        <b>自动识别 / 图表 / 示意图 / 照片</b>，下一次组图会按你的选择处理。</p>
        <h3>序号</h3>
        <p>每张图默认显示自动序号 <code>(a)(b)(c)…</code>，字体固定 Times New Roman。
        如果原图已经自带序号，在「当前图片」里关闭「显示自动序号」，避免出现两层标注。</p>
        <h3>裁剪</h3>
        <p>点「裁剪…」进入非破坏性裁剪：原图不改，只记录归一化裁剪框，随时可以重置。
        裁剪窗口支持整体拖动、四角缩放、比例预设和自动裁白边。应用后，排版会按裁剪后的
        纵横比重新计算。</p>
        """,
    ),
    (
        "layout",
        "排版方式",
        """
        <p>右侧「布局」卡片提供五种方式。默认「自动」适合大多数论文组图。</p>
        <h3>自动</h3>
        <p>先做内容感知：找到示意图后，把面积最大的图表与它组成上方主图带，其余图表分行；
        每一行等高，按图片纵横比分配行内宽度。没有示意图，或示意图是 ≥3:1 的横幅时，
        退回“压在一页内”的规则：横向总高不超过自动限高、且最窄分图不小于 28 mm 时优先横向，
        否则纵向；两者都超限时取更矮的方案。</p>
        <h3>横向</h3>
        <p>等高行排列，每行最多 N 张。适合一组纵横比接近的图。</p>
        <h3>纵向</h3>
        <p>每张图单独一行、居中。超过「单图最大高」的图会等比缩小，适合需要单列阅读的图。</p>
        <h3>网格</h3>
        <p>固定行列，可选择完整显示或裁切填满。适合尺寸相近的图版。</p>
        <h3>手动</h3>
        <p>在画布上自由摆放。详细操作见下一节。即使还没点过「自动组图」，直接切到手动也会以
        当前草稿位置为起点进入手动布局。</p>
        <div class="note">画布宽度上限是 A4 宽度 210 mm，默认 180 mm；高度随内容增长，
        导出时自动裁切到图形外接框。自动限高默认 245 mm，可在布局卡片里调整。</div>
        """,
    ),
    (
        "manual",
        "手动布局与画布操作",
        """
        <h3>移动与缩放</h3>
        <p>切到「手动」后，拖动图片即可移动；拖四角手柄缩放。默认锁定纵横比，在
        「当前图片」里可以解除锁定，并选择多出来的空间是留白还是裁切。没有命中智能参考线时，
        移动会吸附到 1 mm 网格。</p>
        <h3>智能对齐</h3>
        <p>拖动图片时，工具会显示蓝色参考线并吸附到：其他图片的左/右/上/下边线与水平/垂直中心、
        图片之间的等间距（显示为 <code>3.0 mm</code> 这样的间距标记）、画布的左/右/上边与水平中线。
        缩放图片时，活动边也会吸附到其他图片的边线。</p>
        <p>布局卡片里的「智能对齐」开关默认开启；拖动时按住 <code>Alt</code> 可临时关闭吸附。
        参考线只在拖动时显示，松手后消失，不会进入导出图片。</p>
        <h3>碰撞推挤</h3>
        <p>松开鼠标后，重叠的图片会被向下推开，并播放 180 ms 动画。推挤采用向下级联，
        不是任意方向的物理碰撞；同一位置反复拖动可能产生较大的垂直偏移。</p>
        <h3>撤销</h3>
        <p><code>Ctrl+Z</code> 撤销，<code>Ctrl+Shift+Z</code> 重做。撤销覆盖手动几何、裁剪、
        箭头/形状增删与属性、图注、序号、边框、布局设置和图片增删排序；连续输入文字或拖动滑杆
        会合并为一步。</p>
        <h3>画布手势</h3>
        <table>
          <tr><th>操作</th><th>结果</th></tr>
          <tr><td>滚轮</td><td>缩放画布</td></tr>
          <tr><td>空白处拖动</td><td>平移画布</td></tr>
          <tr><td>点击图片</td><td>选中并在右侧显示图片设置</td></tr>
          <tr><td>拖到另一张图上（自动模式）</td><td>交换两张图的位置</td></tr>
          <tr><td>拖到另一张图上（手动模式）</td><td>自由移动并触发推挤</td></tr>
          <tr><td><code>Delete</code></td><td>删除当前选中的箭头或图形形状</td></tr>
          <tr><td><code>Esc</code></td><td>取消正在进行的拖动、连线或缩放</td></tr>
        </table>
        <div class="warn">自动/内容模式下，画布拖拽仍保留“拖到另一张图上交换位置”的行为，
        不会自动切换到手动。需要自由移动时，请先显式切到「手动」，避免两个手势冲突。</div>
        """,
    ),
    (
        "arrows",
        "图片间箭头",
        """
        <p>箭头有两种添加入口，二者操作的是同一份数据。</p>
        <h3>画布拖线</h3>
        <ol>
          <li>选中一张图片，四边中点会出现圆点。</li>
          <li>从圆点拖到另一张图片的圆点或图内，松手创建箭头。</li>
          <li>单击箭头线选中，两端出现锚点圆环；拖动圆环可沿边移动到任意位置。</li>
          <li>双击线或文字框，原地编辑箭头文字。</li>
        </ol>
        <h3>右侧添加</h3>
        <p>在「箭头」卡片选择起点和终点，点「添加箭头」。这里还可以调起点/终点的边与位置、
        走线（直线 / 曲线 / 折线）、曲率、颜色、线宽、虚线、箭头形状与大小。</p>
        <h3>避让、手动拐点与局部放大引出框</h3>
        <p>默认开启「自动避开图片」：路由器会把图片外扩安全距离，按“路径长度 + 转弯惩罚 +
        穿图惩罚”选路，优先从图片间隙通过。两条箭头交叉时，「跨线隆起」会在视觉上层的
        箭头上画一个半圆小桥，避免看成丁字连接。</p>
        <p>当需要手动绕开密集区时，选中箭头后<b>右键画布</b>选择「在此处添加拐点」，拖动蓝色菱形手柄即可调整折线或平滑曲线，右键也可删除拐点或一键「重置为自动路由」。</p>
        <p>将箭头走线类型切换为<b>「局部放大引出框」</b>后，源图上会绘制可拖动和四角缩放的选区方框，并自动连接两条切线到放大分图。</p>
        <p>箭头线默认在图片下层（局部放大引出框在源图上层）；文字标签单独绘制在图片上层并支持主/副上下双文字，双击可编辑、直接拖动文字框可微调位置。</p>
        """,
    ),
    (
        "shapes",
        "图形形状与文字",
        """
        <p>图形形状是自由摆放的注记，不绑定图片，也不参与箭头避让。适合画流程框、圈选区域、
        标注局部结构或补充示意。</p>
        <h3>添加</h3>
        <p>右侧「标注」页签顶部提供「添加文本框」与「添加标尺」快捷按钮，下方按分组点图标即可添加形状；也可以从
        「插入」菜单添加。新标注落在当前视口中心，并做 4 mm 级联偏移，避免完全重叠。</p>
        <p>内置独立<b>文本框</b>、<b>显微标尺</b>（带端帽 <code>|---|</code> 开关）以及 18 种图形形状：块箭头、双向箭头、折线箭头、曲线箭头、循环箭头、V 形箭头、锥形箭头、
        矩形、圆角矩形、圆/椭圆、三角形、菱形、六边形、平行四边形、圆柱体、文档、
        方括号、花括号。双击画布上的文本框、标尺或形状即可原位多行输入。</p>
        <h3>变换</h3>
        <p>选中后可拖动移动、四角缩放、顶部圆手柄旋转。缩放时按住 <code>Shift</code>
        保持比例，默认吸附 1 mm。右侧可精确设置宽高、旋转角度、水平翻转、不透明度，
        以及是否在图片上层。</p>
        <h3>填充与边框</h3>
        <p>填充可开关并单独设色；边框可设颜色、粗细和样式（实线 / 虚线 / 点线）。
        矩形和椭圆关闭填充后可以直接当区域框或高亮圈。</p>
        <h3>文字</h3>
        <p>每个形状支持一个文字框，位置可选内部、上方、下方、左侧、右侧或自由偏移。
        可调字体（Times New Roman / Arial / 微软雅黑 / 黑体 / 宋体）、字号、颜色、
        自动黑白对比、加粗、斜体、文字背景、文字边框，以及是否随形状旋转。
        默认自动对比色会根据填充或背景的亮度选择黑字或白字；中文标签会走中文字体回退。</p>
        <div class="note">线条箭头的文字也支持位置预设：自由 / 线上居中 / 线上方 / 线下方 /
        起点附近 / 终点附近，并可用 X/Y 偏移微调。</div>
        """,
    ),
    (
        "caption",
        "图注",
        """
        <p>图注是<b>可选</b>的。每张图的图注在左侧选中后，到右侧「当前图片」里填写。
        工具按填写内容拼接整图图注：空的分图会被跳过，并保留原序号缺口；
        只有前缀、没有标题句和分图图注时不会生成图注；只填标题句时生成标题-only 图注。</p>
        <h3>图注字段与中英文模板</h3>
        <p>「图注」卡片顶部支持一键切换 <b>英文期刊 (<code>Fig. 1.</code>)</b> 与 <b>中文论文 (<code>图 1</code>)</b> 模板，可自定义前缀、整图标题句、分隔符与结尾句号。</p>
        <h3>查看与复制</h3>
        <p>预览窗口底部会显示拼接后的图注，点「复制」放入剪贴板。图注默认不烧进图片，
        按期刊要求单独放入正文即可。</p>
        <div class="warn">部分分图没填图注时，图注只列已填分图，会保留原序号缺口
        （例如只出现 (a)、(c)）。工具不会自动重编号；如果需要连续编号，请补全或手动调整。</div>
        """,
    ),
    (
        "export",
        "预览、导出与工程",
        """
        <h3>预览</h3>
        <p>点「预览」打开只读预览，和最终导出共用同一个场景，避免“预览正常、导出错位”。
        预览里可以缩放、适应窗口、复制图注，并直接导出 PNG / PDF。</p>
        <h3>导出</h3>
        <table>
          <tr><th>格式</th><th>说明</th></tr>
          <tr><td>PNG / TIFF</td><td>按物理尺寸和 300/600 dpi 计算像素（支持单栏/1.5 栏/双栏预设与透明背景）。适合投稿系统、Word 或 PPT。</td></tr>
          <tr><td>PDF / SVG</td><td>矢量输出，适合期刊排版或导入 Illustrator / Inkscape 后期编辑。文字转为矢量轮廓，保证跨机器字形一致。</td></tr>
        </table>
        <p>导出会裁切到图形外接框。若把「外边距」或边框外扩设得很大，成品会略宽于画布设定值。</p>
        <h3>工程文件</h3>
        <p><code>Ctrl+S</code> 保存为 <code>.figureproj</code>。保存时，图片会复制到同名
        <code>_assets</code> 文件夹；移动工程时请把工程文件和 <code>_assets</code> 一起移动，
        否则会显示“图片缺失”占位图。</p>
        <p>工程记录排版参数、序号、边框、图注、箭头、图形形状和裁剪框。再次打开会恢复全部内容；
        导出的 PNG/PDF 与工程文件相互独立。</p>
        """,
    ),
    (
        "shortcuts",
        "快捷键",
        """
        <table>
          <tr><th>快捷键</th><th>功能</th></tr>
          <tr><td class="key"><code>Ctrl+N</code></td><td>新建工程</td></tr>
          <tr><td class="key"><code>Ctrl+I</code></td><td>导入图片</td></tr>
          <tr><td class="key"><code>Ctrl+C</code></td><td>复制选中的文本框或形状</td></tr>
          <tr><td class="key"><code>Ctrl+V</code></td><td>粘贴剪贴板图片或已复制的标注</td></tr>
          <tr><td class="key"><code>Ctrl+D</code></td><td>为选中的标注创建副本</td></tr>
          <tr><td class="key"><code>Ctrl+O</code></td><td>打开工程（也支持拖入 .figureproj）</td></tr>
          <tr><td class="key"><code>Ctrl+S</code></td><td>保存工程</td></tr>
          <tr><td class="key"><code>Ctrl+Shift+S</code></td><td>另存为</td></tr>
          <tr><td class="key"><code>Ctrl+E</code></td><td>导出 PNG</td></tr>
          <tr><td class="key"><code>Ctrl+Shift+C</code></td><td>复制图注</td></tr>
          <tr><td class="key"><code>Ctrl+Z</code></td><td>撤销</td></tr>
          <tr><td class="key"><code>Ctrl+Shift+Z</code></td><td>重做</td></tr>
          <tr><td class="key"><code>方向键</code></td><td>微调选中标注或手动图片位置（1 mm；Shift 5 mm；Alt 0.2 mm）</td></tr>
          <tr><td class="key"><code>Space + 拖动</code></td><td>平移画布（也可用鼠标中键拖动，Shift+滚轮横向滚动）</td></tr>
          <tr><td class="key"><code>Delete</code></td><td>删除选中的箭头或图形形状</td></tr>
          <tr><td class="key"><code>Esc</code></td><td>取消当前拖动 / 框选 / 连线 / 缩放，或关闭内联编辑</td></tr>
          <tr><td class="key"><code>F1</code></td><td>打开本帮助</td></tr>
          <tr><td class="key"><code>Ctrl+Q</code></td><td>退出</td></tr>
        </table>
        <p class="muted">鼠标：Ctrl+滚轮缩放画布；空白处左键拖拽框选（Ctrl/Shift 单击加减选）；
        Space+左键或中键拖动平移；双击箭头或文本框/形状原位编辑文字（Ctrl+Enter 完成）；
        直接拖动箭头文字或外置标注文字可微调偏移。</p>
        """,
    ),
    (
        "faq",
        "常见问题",
        """
        <h3>打开工程后图片显示“图片缺失”</h3>
        <p>工程文件和同名 <code>_assets</code> 文件夹没有一起移动。把两者放到同一目录再打开；
        如果图片已被删除，只能重新导入并重新排版。</p>
        <h3>Windows 首次运行提示“未知发布者”</h3>
        <p>exe 没有代码签名，SmartScreen 可能拦截。确认文件来自本项目 Releases 页面后，
        点“更多信息 → 仍要运行”。源码运行不会触发这个提示。</p>
        <h3>导出的图比画布宽</h3>
        <p>导出按图形外接框裁切。检查「外边距」和边框外扩是否设得过大，或把画布宽度调小。</p>
        <h3>箭头被图片挡住了</h3>
        <p>箭头线本来就在图片下层，这是为了避免遮挡图片内容。把箭头拖到图片间隙，
        或调整端点位置；文字标签在上层，不会被图片盖住。</p>
        <h3>拖动时没有对齐参考线</h3>
        <p>智能对齐只在「手动」布局下生效，自动模式拖动仍是交换位置。确认布局卡片里的
        「智能对齐」已打开，并且没有按住 <code>Alt</code>；参考线只在拖动过程中显示，松手即消失。</p>
        <h3>切换手动后图片没有推挤动画</h3>
        <p>推挤只在松开鼠标、且发生重叠时触发。若从草稿直接切到手动，第一次摆放也会按手动布局
        处理；如果仍无动画，确认没有按住 <code>Esc</code> 取消当前操作。</p>
        <h3>字号或字体看起来不对</h3>
        <p>图内序号固定使用 Times New Roman；界面使用 Segoe UI / Microsoft YaHei UI。
        如果系统缺少 Times New Roman，PDF 会退回可用字体，建议在目标机器上预览后再投稿。</p>
        <h3>想建议功能或报告问题</h3>
        <p>到 <a href="{issues}">GitHub Issues</a> 提交，附上版本号、Windows 版本、复现步骤和截图。
        请勿上传未发表的论文图片或敏感数据。</p>
        """.format(issues=ISSUES_URL),
    ),
    (
        "updates",
        "更新与反馈",
        """
        <p>Figure Studio 是开源工具，后续更新、问题修复和使用说明都会发布在 GitHub：</p>
        <ul>
          <li>项目主页：<a href="{repo}">{repo}</a></li>
          <li>版本与安装包：<a href="{releases}">{releases}</a></li>
          <li>问题反馈：<a href="{issues}">{issues}</a></li>
          <li>作者：<a href="{author}">{author}</a></li>
        </ul>
        <p class="muted">当前版本 {version} · {license} · {copyright}</p>
        """.format(
            repo=REPO_URL, releases=RELEASES_URL, issues=ISSUES_URL,
            author=AUTHOR_URL, version=APP_VERSION, license=LICENSE_NAME,
            copyright=COPYRIGHT,
        ),
    ),
]


def build_help_html() -> str:
    body = "\n".join(
        f'<h2 id="{anchor}">{title}</h2>\n{content}'
        for anchor, title, content in HELP_SECTIONS
    )
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>{HELP_CSS}</style></head>
<body>
<h1>{APP_NAME} 使用帮助</h1>
<p class="muted">版本 {APP_VERSION} · 最后更新 2026-12-30 ·
<a href="{REPO_URL}">GitHub 项目主页</a></p>
<p>{APP_TAGLINE}</p>
{body}
</body></html>"""


HELP_HTML = build_help_html()


def open_url(url: str) -> None:
    QDesktopServices.openUrl(QUrl(url))


class HelpDialog(QDialog):
    """Scrollable user guide with a section navigator."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(f"使用帮助 — {APP_NAME}")
        self.setWindowIcon(theme.app_icon())
        avail_w, avail_h = theme.available_size(self)
        min_w = min(900, max(640, avail_w - 60))
        min_h = min(660, max(440, avail_h - 100))
        self.setMinimumSize(min_w, min_h)
        self.resize(
            max(min_w, min(1080, avail_w - 80)),
            max(min_h, min(840, avail_h - 100)),
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 20)
        root.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(12)
        icon = QLabel()
        icon.setPixmap(theme.app_icon().pixmap(44, 44))
        icon.setFixedSize(44, 44)
        header.addWidget(icon)
        titles = QVBoxLayout()
        titles.setSpacing(1)
        title = QLabel("使用帮助")
        title.setObjectName("AppTitle")
        subtitle = QLabel("从导入图片到导出投稿图，按主题查找操作说明")
        subtitle.setObjectName("AppSubtitle")
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles)
        header.addStretch(1)
        header.addWidget(PillLabel(f"v{APP_VERSION}", "info"))
        root.addLayout(header)

        body = QHBoxLayout()
        body.setSpacing(12)

        self.nav = QListWidget()
        self.nav.setFixedWidth(190)
        self.nav.setFrameShape(QFrame.NoFrame)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.nav.setStyleSheet(
            f"""
            QListWidget {{
                background: transparent; border: none; outline: none;
                padding: 2px;
            }}
            QListWidget::item {{
                height: 36px; padding-left: 12px; border-radius: 8px;
                color: {theme.TEXT_2};
            }}
            QListWidget::item:hover {{ background: #ECECEE; color: {theme.TEXT}; }}
            QListWidget::item:selected {{
                background: #EAF3FE; color: {theme.ACCENT}; font-weight: 600;
            }}
            """
        )
        for anchor, title_text, _ in HELP_SECTIONS:
            item = QListWidgetItem(title_text)
            item.setData(Qt.UserRole, anchor)
            self.nav.addItem(item)
        self.nav.currentRowChanged.connect(self._jump)
        body.addWidget(self.nav)

        card = QFrame()
        card.setObjectName("Card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(1, 1, 1, 1)
        self.browser = QTextBrowser()
        self.browser.setOpenExternalLinks(True)
        self.browser.setFrameShape(QFrame.NoFrame)
        self.browser.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.browser.document().setDefaultStyleSheet(HELP_CSS)
        self.browser.setHtml(HELP_HTML)
        self.browser.setStyleSheet(
            f"QTextBrowser {{ background: transparent; border: none; padding: 10px 16px; }}"
        )
        card_layout.addWidget(self.browser)
        body.addWidget(card, 1)
        root.addLayout(body, 1)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        repo_btn = make_button("GitHub 项目主页", ghost=True)
        issue_btn = make_button("报告问题", ghost=True)
        close_btn = make_button("关闭", primary=True)
        repo_btn.clicked.connect(lambda: open_url(REPO_URL))
        issue_btn.clicked.connect(lambda: open_url(ISSUES_URL))
        close_btn.clicked.connect(self.accept)
        footer.addWidget(repo_btn)
        footer.addWidget(issue_btn)
        footer.addStretch(1)
        footer.addWidget(close_btn)
        root.addLayout(footer)

        QTimer.singleShot(0, lambda: self.nav.setCurrentRow(0))

    def _jump(self, row: int) -> None:
        if row < 0 or row >= self.nav.count():
            return
        anchor = self.nav.item(row).data(Qt.UserRole)
        self.browser.scrollToAnchor(str(anchor))


class AboutDialog(QDialog):
    """Product identity, author and update links."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle(f"关于 {APP_NAME}")
        self.setWindowIcon(theme.app_icon())
        avail_w, avail_h = theme.available_size(self)
        width = min(600, max(480, avail_w - 60))
        height = min(540, max(460, avail_h - 100))
        self.setFixedWidth(width)
        self.setMinimumHeight(height)
        self.resize(width, height)

        root = QVBoxLayout(self)
        root.setContentsMargins(30, 26, 30, 22)
        root.setSpacing(14)

        head = QHBoxLayout()
        head.setSpacing(18)
        icon = QLabel()
        icon.setPixmap(theme.app_icon().pixmap(84, 84))
        icon.setFixedSize(84, 84)
        head.addWidget(icon)

        titles = QVBoxLayout()
        titles.setSpacing(2)
        name = QLabel(APP_NAME)
        name.setStyleSheet("font-size: 24pt; font-weight: 700;")
        version = QLabel(f"版本 {APP_VERSION}")
        version.setObjectName("AppSubtitle")
        titles.addWidget(name)
        titles.addWidget(version)
        titles.addStretch(1)
        head.addLayout(titles)
        head.addStretch(1)
        root.addLayout(head)

        tagline = QLabel(APP_TAGLINE)
        tagline.setWordWrap(True)
        tagline.setStyleSheet(
            f"font-size: 12pt; font-weight: 600; color: {theme.TEXT};"
        )
        root.addWidget(tagline)
        desc = QLabel(APP_DESCRIPTION)
        desc.setWordWrap(True)
        desc.setObjectName("Hint")
        root.addWidget(desc)

        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet(f"background: {theme.BORDER}; border: none;")
        root.addWidget(divider)

        author_row = QHBoxLayout()
        author_row.setSpacing(10)
        author_label = QLabel("作者")
        author_label.setObjectName("FieldLabel")
        author_label.setFixedWidth(56)
        author_value = QLabel(
            f'<a href="{AUTHOR_URL}" style="color:{theme.ACCENT}; '
            f'text-decoration:none;">{AUTHOR}</a>'
        )
        author_value.setOpenExternalLinks(True)
        author_value.setTextInteractionFlags(Qt.TextBrowserInteraction)
        author_row.addWidget(author_label)
        author_row.addWidget(author_value)
        author_row.addStretch(1)
        license_label = QLabel(f"许可证　{LICENSE_NAME}")
        license_label.setObjectName("Hint")
        author_row.addWidget(license_label)
        root.addLayout(author_row)

        links = QFrame()
        links.setObjectName("Inset")
        links_layout = QVBoxLayout(links)
        links_layout.setContentsMargins(14, 10, 14, 10)
        links_layout.setSpacing(6)
        for label, url in (
            ("GitHub 主页", AUTHOR_URL),
            ("项目仓库", REPO_URL),
            ("版本更新", RELEASES_URL),
            ("问题反馈", ISSUES_URL),
        ):
            row = QHBoxLayout()
            row.setSpacing(10)
            key = QLabel(label)
            key.setObjectName("FieldLabel")
            key.setFixedWidth(72)
            value = QLabel(
                f'<a href="{url}" style="color:{theme.ACCENT}; '
                f'text-decoration:none;">{url}</a>'
            )
            value.setOpenExternalLinks(True)
            value.setTextInteractionFlags(Qt.TextBrowserInteraction)
            row.addWidget(key)
            row.addWidget(value)
            row.addStretch(1)
            links_layout.addLayout(row)
        root.addWidget(links)

        note = QLabel(
            "关注项目仓库以获取新版本。遇到问题时，请附上版本号与复现步骤；"
            "请勿上传未发表的论文图片或敏感数据。"
        )
        note.setWordWrap(True)
        note.setObjectName("Hint")
        root.addWidget(note)

        root.addStretch(1)
        copyright_label = QLabel(COPYRIGHT)
        copyright_label.setObjectName("Hint")
        root.addWidget(copyright_label)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        help_btn = make_button("使用帮助", ghost=True)
        update_btn = make_button("检查更新", ghost=True)
        close_btn = make_button("关闭", primary=True)
        help_btn.clicked.connect(self._show_help)
        update_btn.clicked.connect(lambda: open_url(RELEASES_URL))
        close_btn.clicked.connect(self.accept)
        footer.addWidget(help_btn)
        footer.addWidget(update_btn)
        footer.addStretch(1)
        footer.addWidget(close_btn)
        root.addLayout(footer)

    def _show_help(self) -> None:
        HelpDialog(self).exec()
