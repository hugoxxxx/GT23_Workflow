# GT23 Film Workflow / GT23 胶片工作流

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)
[![Version](https://img.shields.io/badge/version-2.5.1-blue.svg)](https://github.com/hugoxxxx/GT23_Workflow/releases/tag/v2.5.1)
[![Development](https://img.shields.io/badge/dev-2.6.0--dev-555555)](./RELEASE_NOTES_v2.6.0.md)

---

### 🎞️ Documentation / 项目文档

**GT23 Film Workflow** is a Windows application for adding borders and camera details to photographs, and making contact sheets from 35 mm and medium format film scans.

**GT23 胶片工作流**，最常用的就两样，给照片加个边框，给一卷底片做张索引。

胶片扫描件里，往往找不到当时用的相机、镜头，更别说胶卷型号了。譬如下面这卷，用的是 Contax T3，镜头是 Sonnar T* 35mm F2.8，胶卷是富士 SUPERIA X-TRA 400。把这几项存成一个拍摄预设，整卷都可以用。换成数码照片，直接读 EXIF 就行。

**[📥 Windows 单文件版 v2.5.1](https://github.com/hugoxxxx/GT23_Workflow/releases/download/v2.5.1/GT23_Workflow_v2.5.1.exe)**　·　[历次发布 / Releases](https://github.com/hugoxxxx/GT23_Workflow/releases)　·　[也赶一回 Rust 重构的潮流 / v2.6.0 开发手记](./RELEASE_NOTES_v2.6.0.md)

---

## 1. 🖼️ GUI Preview / 界面预览

**Contax T3 · Fujifilm SUPERIA X-TRA 400**　以下为 v2.6.0 开发版实拍样片及操作界面，点击图片可放大。

| ① Frame / 构图 · 磨砂玻璃 | ② Info / 信息 · 浅色边框 |
|:---:|:---:|
| [![构图与磨砂玻璃边框](./previews/v2.6.0/frame.png)](./previews/v2.6.0/frame.png) | [![机型、镜头与胶片](./previews/v2.6.0/info.png)](./previews/v2.6.0/info.png) |
| **③ Files / 文件与导出 · 石板青** | **④ Contact Sheet / 135 底片索引** |
| [![石板青与 JPG 导出设置](./previews/v2.6.0/files.png)](./previews/v2.6.0/files.png) | [![27 张 T3 样片的底片索引](./previews/v2.6.0/contact.png)](./previews/v2.6.0/contact.png) |

---

## 2. 📦 Installation / 安装及使用

1. **Download / 下载**　Windows 版只有一个 EXE，放到自己常用的文件夹，双击运行。首次提示同步相机图标时选「是」，也可以稍后点「帮助 → 同步边框资源」。
2. **Import / 导入**　把扫描件放进 `photos_in`，也可自己选目录。单独加几张，点缩略图栏的「＋」。从 v2.6.0 起，点空白预览区也可以选照片。
3. **Export / 导出**　边框工具点「导出全部」，底片索引点「导出底片索引」。默认存到 `photos_out`，同名文件自动编号。换电脑时，记得把 EXE 旁边的 `user_presets.json` 一起带走，里面有自己存的胶片和预设。

---

## 3. 📷 Border Tool / 边框工具

### ① Composition / 构图

浅色、深色、磨砂玻璃、石板青、马卡龙、彩虹、樱花粉，共 7 种边框。比例栏最右边的图标用来交换横竖方向。

1. **完整显示**　保留整张照片，按所选比例补白。假如一张竖片要做成方图，还想左右贴边，就得裁掉一部分上下画面。
2. **填充画框 · 裁切**　接上面的例子，选 1:1，左右边距填 0，上下拖动取景，双击回到中间。
3. **自由**　拖哪条边就改哪条边的留白，拉角可以同时改两边。直接拖照片，画框大小不变。拖动时有吸附和参考线，按住 Shift 锁定方向，Esc 取消。

### ② DataBack & Camera Logos / 拍摄信息及相机图标

1. 胶片项目可以自己填机型、镜头、快门、光圈、ISO。留空的项目照旧读原图。关掉「自动识别胶片」，选好胶卷，在「拍摄预设」旁点「保存」。
2. 胶片里有 CineStill 50D、400D、800T、BwXX，也有 HARMAN Phoenix 200 和 Phoenix II 200，俗称红凤凰、蓝凤凰。列表里找不到的，点「新增」。边框和底片索引共用，换卷名不会改照片颜色。
3. 「构图 → 边距与排版」可以切换相机图标和文字。主副标题各自可拖，双击哪行就复位哪行。想两行都去掉，选「纯净模式」。

**[📸 Museum of Logos / 手绘相机图标一览](./previews/logos/LOGO_FULL_MAP.jpg)**

### ③ Files & Export / 文件与导出

1. **输入**　JPG、JPEG、PNG、TIF、TIFF、HEIC、HEIF、WebP、AVIF、BMP。多帧文件取主图或首帧。刷新文件夹会重建队列，逐张调好的设置也会重置。
2. **批量**　「应用样式到全部」保留各张照片的旋转和 EXIF。也可以只同步给同画幅、同旋转的照片。整批覆盖拍摄信息，另开「全局应用 EXIF」。
3. **输出**　8 位 sRGB JPG，透明处铺白。加框前长边可选 2048、3000、4500 像素或原始尺寸，质量可选 85%、90%、95%、100%，默认 4500 像素、95%。勾选 10 MB 限制后，超出才降低质量。
4. **EXIF**　默认保留，可能含拍摄位置。发到网上之前可以关掉，已经印在边框上的两行字还在。

---

## 4. 🎞️ Contact Sheet / 底片索引

1. **135**　标准卷做成一张 8 × 10 英寸、600 DPI 的索引。36 张以内竖排，每行 6 张。第 37 张开始横排，37～40 张每行 7 张，41～46 张每行 8 张。再多就自动选方向和列数。超过 36 张，最后一张后面留一格黑片，再接弧形片尾。
2. **135HF**　拍半格的，打开「半格模式」，按扫描方向选横版或竖版。关掉后回到原来识别的画幅。
3. **120**　支持 645、6×6 和 6×7。中画幅和半格超过一页，点预览图翻页。

选好文件夹就能看排版。胶片、乳剂号、日期、EXIF 和排序都可以改。遇到读不出的照片，程序跳过后重新排版，文件名见生成日志。

[看 36、37、40、41、46、47、72 张的排版区别](./RELEASE_NOTES_v2.5.1.md)　·　[普通齿孔](./previews/details/sprocket_std.png)　·　[电影卷齿孔](./previews/details/sprocket_movie.png)

---

## 5. 📝 Version History / 版本记录

1. [v2.6.0 开发版](./RELEASE_NOTES_v2.6.0.md)　Python 和 Rust 各做了什么，5 张照片到底能省几秒。另修复投影横线和底片索引换胶片慢的问题。
2. [v2.5.1](./RELEASE_NOTES_v2.5.1.md)　底片索引实时预览，标准 135 自动排版。
3. [v2.5.0](./RELEASE_NOTES_v2.5.0.md)　浅色界面、自由构图、标题拖动、自定义胶片和拍摄预设。
4. [Change Log / 完整更新记录](./change_log.md)

## 6. 🧰 Build from Source / 源码运行及打包

<details>
<summary>Python 3.11 · Windows x64 · 可选 Rust 加速</summary>

推荐 Windows x64 和 Python 3.11。在 PowerShell 中运行以下命令，依赖使用清华镜像。

```powershell
git clone --recurse-submodules https://github.com/hugoxxxx/GT23_Workflow.git
cd GT23_Workflow
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-gui.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
.\.venv\Scripts\python.exe main.py
```

如果 SVG 齿孔渲染提示缺少 Cairo，参阅 [Cairo 安装说明](./CAIRO_INSTALL.md)。已准备好环境的 Windows 用户也可以用 `start_gui.bat` 启动。相机图标位于子模块 `GT23_Assets/logos`。

- **验证**　在装好依赖的环境里运行 `python -B -m unittest discover -s tests -v` 和 `python -B main.py --self-test`。
- **打包**　`build_gui.bat` 生成常规版，`build_gui.bat --native` 生成混合版。混合版需要额外的构建环境，详见 [Rust 构建、测试和第三方依赖](./native/README.md)。

</details>

---

## 7. 🏛️ About the Name 项目名称由来

The project name "GT23" is an homage to two legendary Contax compact cameras that profoundly influenced my journey in film photography: the **G2** and **T3**. They were once my cherished possessions, but were eventually parted with due to circumstance. Since then, their prices have soared beyond reach, making a reunion a distant hope. The memories captured with these two outstanding cameras remain vivid, and when I set out to develop a film photography tool, honoring them by name was the only fitting choice.

项目名称 "GT23" 致敬了影响我胶片摄影之路的两部 Contax 传奇紧凑型相机：**G2** 和 **T3**。它们曾是我的珍藏，但因缘际会最终出手。此后价格飙升，再也难以企及，重逢无望。用这两部杰出相机拍摄的记忆依然鲜活，当我着手开发一款胶片摄影工具时，用它们的名字致敬，是唯一合适的选择。

---

## 8. ⚖️ License / 许可证
MIT License - See [LICENSE](LICENSE) for details. / MIT 许可证 - 详见 LICENSE 文件。

---
*Stay analog in a digital world. 🎞️📸*
