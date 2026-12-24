# GT23 Film Workflow (v2.5.1)

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Version](https://img.shields.io/badge/version-2.5.1-blue.svg)](https://github.com/hugoxxxx/GT23_Workflow/releases)

---

### 🎞️ Documentation / 项目文档

**GT23 Film Workflow** is a professional automation suite designed for film photographers. It bridges the gap between analog scans and digital presentation by simulating physical film aesthetic logic, restoring shooting metadata (EXIF) onto glowing "DataBacks", and generating industrial-grade contact sheets.
/ **GT23 Film Workflow** 是一款专为胶片摄影师打造的专业自动化工具。它旨在打破扫描件与数字展示之间的隔阂：通过模拟真实的物理底片排版逻辑，将拍摄元数据（EXIF）以“数码背印”形式还原至画面，并提供工业级的底片索引（Contact Sheet）生成能力。

---

## 🎞️ v2.5.1 底片索引

[下载 Windows 单文件版](https://github.com/hugoxxxx/GT23_Workflow/releases/download/v2.5.1/GT23_Workflow_v2.5.1.exe) · [查看本版修复和 7 组排版预览](./RELEASE_NOTES_v2.5.1.md) · [v2.5.0 更新记录](./RELEASE_NOTES_v2.5.0.md)

打开「底片索引」，选定文件夹即可预览。切换半格、修改方向、胶片、乳剂号、日期、EXIF 或排序，右侧会自动更新。关闭半格后会恢复之前识别的画幅。多页时点图翻页，点「导出底片索引」才会把 JPG 写入 `photos_out`。

标准 135 拍到第 37 张，索引会从竖版转成横版。下面用中性灰照片演示第 40 张和第 41 张之间的排版变化。黑格后面是弧形片尾。

| 40 张 · 每行 7 张 | 41 张 · 每行 8 张 |
|:---:|:---:|
| [![40 张，每行 7 张](./previews/v2.5.1/135-40.jpg)](./previews/v2.5.1/135-40.jpg) | [![41 张，每行 8 张](./previews/v2.5.1/135-41.jpg)](./previews/v2.5.1/135-41.jpg) |

### 社交分享

边框和底片索引都可读取 JPG/JPEG、PNG、TIF/TIFF、HEIC/HEIF、WebP、AVIF、BMP。多帧文件读取主图或首帧。输出统一为 8 位 sRGB JPG，透明区域铺白底，带有效 ICC 的图片转换为 sRGB。没有可用配置文件时按普通 RGB 处理。

在「文件与导出」调整整批边框照片。长边指加框前的照片，预览上方显示含边框的成品尺寸。可选 2048、3000、4500 像素或原始尺寸，默认 4500。质量可选 85%、90%、95%、100%，默认 95%。开启 10 MB 限制后仅在超限时降低质量，保持尺寸。若最低质量仍超限会提示调整尺寸。底片索引沿用画幅模板，独立生成 JPG。

「保留 EXIF」默认开启，可能包含拍摄位置。公开分享前可关闭，关闭后不会写入 EXIF，但已绘在边框上的相机、镜头等文字仍会显示。

底片索引提示「部分完成」时请在日志中核对出错文件。重新导出会保留已有作品，同名文件自动编号。

### 胶片与拍摄预设

多个窗口可以分别保存不同预设。如果同一条目已被其他窗口修改，请重新打开应用，核对最新内容后再保存。预设目录中的 `user_presets.json.lock` 是协调写入的锁文件，关闭应用后仍可保留。

- 在「信息 → 胶片选择」或「底片索引 → 胶片信息」关闭自动识别，即可选用 CineStill 50D、400D、800T、BwXX，以及 HARMAN Phoenix 200（红凤凰）和 Phoenix II 200（蓝凤凰）。红蓝昵称只出现在列表中。这里设置的是边框文字和索引标记，不会改变照片色调。
- 点「新增」输入自己的胶片名称，保存后当前页会切到手动选择，两页共用这份列表。「删除」仅移除自定义条目，已设好的照片与预设保留原名称。
- 在边框工具的「信息」页填写品牌、机型、镜头、快门（如 1/125）、光圈（如 2.8）和 ISO（如 200）。留空的字段沿用原图。点「拍摄预设」旁的「保存」并命名，下次从下拉框套用。同名保存需确认覆盖，可点「删除」移除预设。
- 预设记录工作模式、胶片自动识别开关、手动胶片选择和以上字段及其显示开关。要固定某一款胶片，请关闭自动识别后再保存。预设不更改构图、旋转或「全局应用 EXIF」开关。开启全局应用时，EXIF 覆盖值会作用于整批照片。胶片模式下，ISO 可以写入保留的 EXIF，边框仍显示胶片名。
- Windows 单文件版将自定义胶片和预设保存在程序旁的 `user_presets.json`。换目录时请一并保留。旧版机型收藏仍可使用。

### 相机图标与文字

在「构图 → 边距与排版」切换「使用相机图标」。默认优先使用图标，找不到时显示文字。关闭后，品牌和机型按「主标题字体」与「主字号」排版。镜头专属标识由下方的独立开关控制。可逐张设置、保存到边框预设或点「应用样式到全部」。切换显示方式不更改 EXIF。

### 拖动主副标题

在边框预览里，把鼠标移到主标题、相机图标或副标题上，出现红色虚线框后即可单独拖动。按住 Shift 锁定方向，靠近画框中心、照片边缘或另一行标题时会显示吸附参考线。按 Esc 取消，双击某行撤销该行的拖动，点「标题复位」清除两行的拖动偏移。原有文字偏移与行距设置保持不变。

位置随照片保存，可写入边框预设或通过「应用样式到全部」同步。纯净模式不显示标题。

### 自由构图

在「构图」选择「自由」，鼠标靠近成品外框时会出现手柄。

- 接近水平或垂直方向拖动照片和四角时，程序会忽略另一方向的小幅抖动。明显斜拖可恢复自由移动。按住 Shift 可锁定起始方向。
- 拖动时显示画框中线和三分线，红线提示锁定方向、居中或贴边。单独拖动一条边时，靠近对侧边距会自动吸附为等宽。参考线不会导出。
- 拖动照片可在已有留白内上下左右移动，成品尺寸不变。没有留白的方向需要先向外拉边框。横向移出中心时会自动关闭左右同步。
- 拖一条边改变对应边距，拖角同时调整横向和纵向边距。开启「左右边框同时调整」时，拖任一侧会同时改变两侧。
- 拖动时四边像素值与成品尺寸实时更新，靠近中心或边缘时自动吸附。松手后重新绘制文字和阴影。也可在输入框直接填写像素值。
- 双击照片或点「位置归零」会在当前画框内居中。拖动中按 Esc 可取消本次调整。

### 操作步骤

1. 在「文件与导出」选择输入和输出目录，或点击缩略图栏的 ＋ 添加照片。刷新文件夹会重建队列并重置逐图设置。
2. 在「构图」选择比例，图标栏最右侧可交换横竖方向。「完整显示」保留整张照片，并显示按比例补白后的实际边距。竖图做成 1:1 且左右贴边时，选「填充画框 · 裁切」，将左右边距设为 0，再上下拖动照片选择保留区域。双击照片恢复居中。拖动两栏之间的分隔线可预览新位置，松手后调整栏宽。
3. 修改只作用于当前照片。需要批量应用时，可同步至同画幅、同旋转的照片，或点「应用样式到全部」。旋转和 EXIF 仍按照片保存。「信息」里的全局 EXIF 开关单独控制导出覆盖。
4. 「导出全部」使用点击时的设置，停止操作会等待当前照片完成。重名成品自动追加序号，失败详情可在日志中查看。
5. 「底片索引」中，标准 135 胶卷按 10 × 8 英寸、600 DPI 输出。36 张以内沿用竖版，每行 6 张。37～40 张横排，每行 7 张；41～46 张横排，每行 8 张。超过 46 张时自动选择横竖方向和列数。超过 36 张的整卷仍排在一页，最后一张后留一格黑片，再接弧形片尾。其他画幅仍按原容量分页，点击预览翻页。

Windows 通过 `start_gui.bat` 启动，使用 `build_gui.bat` 打包到 `dist/<版本号>/`。开发版可用 `build_gui.bat --native` 打包 [Rust 混合导出引擎](native/README.md)。安装依赖使用清华和阿里云镜像。相机图标库沿用外部 `GT23_Assets/logos` 目录。
在开发环境中运行 `python -m unittest discover -s tests -v`。可执行文件支持 `--self-test`，使用临时测试照片核对预览、导出比例和 EXIF，成功退出码为 0。

测试整卷排版时，运行 `python scripts/sample_roll.py 135 37`，在「底片索引」里选择终端显示的临时目录。测试结束后回到终端按回车，脚本会清理副本。画幅可选 `135`、`645`、`66`、`67`，省略张数时分别生成 36、16、12、10 张。

## ✨ Featured in v2.4.0 / 历史特性

### 🎨 Slate Teal Theme / 石板青主题
- **Industrial Aesthetic**: Introducing an exclusive deep teal palette with Gamma 1.6 optical simulation. / **工业级质感**：全新的“石板青”方案，具备 Gamma 1.6 光学仿真特性与结构化漫反射投影模型。
- **Frosted Glass Blur**: Dynamic blur effect that automatically adapts text color for readability. / **磨砂玻璃虚化**：新增动态背景虚化边框，支持根据亮度自动切换文字黑白逻辑。

### 📸 Precision Composition / 像素级控制
- **Pixel-level Control**: Margins changed from ratios to exact pixels for ultimate precision. / **像素级微调**：边距单位全面转为像素，支持照片在画框内的双轴精细平移与重心调整。
- **Radar v2 Safety**: Real-time overflow detection and photo-text collision alerts. / **安全预警系统**：实时监测元数据溢出与碰撞，确保每一张作品的构图完美。

---

## 🖼️ GUI Preview / 界面预览

<table>
  <tr>
    <td align="center">
      <strong>Border Controller / 构图控制</strong><br>
      <img src="./previews/v2.4.0/border_settings.png" width="100%" alt="GUI1">
    </td>
    <td align="center">
      <strong>Multi-aspect Adaptive / 画幅自适应</strong><br>
      <img src="./previews/v2.4.0/multi_aspect_ratio.png" width="100%" alt="GUI2">
    </td>
  </tr>
</table>

---

## 🚀 Key Features / 核心功能

* **Dual Toolsets / 双重工具集**: 
    * **Border Tool**: Professional processing for individual scans with real-time preview and EXIF toggle. / **边框美化工具**：为单张扫描件提供专业的裁剪、填充及美化，支持实时预览。
    * **Contact Sheet**: Automated industrial-grade index sheet generation. / **底片索引工具**：自动化生成具备物理底片质感的印像页。

* **Dynamic DataBack / 动态背印**:
    * Automatically reads EXIF and renders glowing orange LED fonts. / 自动读取 EXIF 参数，采用仿真 LED 橙色数码管字体呈现背景标印。

* **Museum of Logos (160+) / 手工图标博物馆**:
    - Expanded to **160+ logos** meticulously traced from original vintage documentation. / 跨越式更新至 **160+** 款，每一格图标均来自相机原始时代的纸质文献。

<p align="center">
  <img src="./previews/logos/LOGO_FULL_MAP.jpg" width="100%" alt="LOGOMAP">
</p>

---

## 📦 Installation / 安装指南

1. **Download**: Get the latest `.exe` package. / **下载**：获取最新的 `.exe` 独立运行程序。
2. **Sync**: First run to sync icon and film stock library. / **同步**：首次运行点击“是/Yes”，自动同步图标与胶片资产库。
3. **Usage**: Put photos in `photos_in/`, get results in `photos_out/`. / **使用**：照片放入 `photos_in/`，处理结果在 `photos_out/`。

---

## 🗺️ Roadmap / 路线图
- [x] **v2.4.x**: Slate Teal Theme, Pixel-level Precision, Radar v2. / **v2.4.x**：石板青主题、像素级精度、Radar v2 安全系统。
- [ ] **v2.5.x**: Next-Gen Modern UI Redesign & UX Optimization. / **v2.5.x**：下一代现代感 UI 视觉重构、交互体验极致优化。

---

## 🏛️ About the Name / 项目名称由来

The project name "GT23" is a homage to two legendary Contax compact cameras that profoundly influenced my journey in film photography: the **G2** and **T3**. They were once my cherished possessions, but were eventually parted with due to circumstance. Since then, their prices have soared beyond reach, making a reunion a distant hope. The memories captured with these two outstanding cameras remains vivid, and when I set out to develop a film photography tool, honoring them by name was the only fitting choice.

/ 项目名称 "GT23" 致敬了影响我胶片摄影之路的两部 Contax 传奇紧凑型相机：**G2** 和 **T3**。它们曾是我的珍藏，但因缘际会最终出手。此后价格飙升，再也难以企及，重逢无望。用这两部杰出相机拍摄的记忆依然鲜活，当我着手开发一款胶片摄影工具时，用它们的名字致敬，是唯一合适的选择。

---

## ⚖️ License / 许可证
MIT License - See [LICENSE](LICENSE) for details. / MIT 许可证 - 详见 LICENSE 文件。

---
*Stay analog in a digital world. 🎞️📸*
