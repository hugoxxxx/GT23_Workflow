# 第二轮实验 · 浅色边框 JPEG 导出

这轮研究把原片解码、色彩转换、缩放、边框和阴影合成、JPEG 编码放进一次 DLL 调用。结果适用于默认浅色主题的这组样本。正式程序、常规打包脚本和版本号都没有改动。

## 同机复测

Windows x64、i5-14490F、16 GB、Python 3.11、Pillow 12、Rust 1.100.1 GNU、libjpeg-turbo 3.1.2、Little CMS 2.17。沿用 5 张本地带 ICC 的 RGB JPEG，照片长边 4500 像素、质量 95、4:4:4、保留 EXIF。每个方案独立启动子进程，三轮正序、逆序、正序，取中位数。时间从开始批量处理到最后一份成品写完，包含文件读写、布局和图标文字，排除程序启动、DLL 加载、文件哈希及测试素材准备。CPU 为进程 CPU 时间除以墙钟时间和 16 个逻辑处理器，内存取进程峰值工作集。

| 5 张方案 | 时间 | 平均 CPU | 峰值内存 |
|---|---:|---:|---:|
| Python 顺序 | 8.458 s | 6.17% | 603 MiB |
| Python 预读（当前开发版） | 6.256 s | 8.34% | 869 MiB |
| Python 双任务实验 | 4.699 s | 11.31% | 1121 MiB |
| 第一轮 Rust 缩放、阴影和预读 | 5.017 s | 10.39% | 823 MiB |
| Rust 新流程，单任务 | 3.086 s | 12.16% | 363 MiB |
| Rust 新流程，双任务 | 1.757 s | 23.17% | 530 MiB |

- 单张单独启动任务，首张原片 6550 × 6550。Python 1.737 s，Rust 0.660 s，时间缩短 62.0%。
- 36 个任务使用 5 张原片按顺序循环复制到临时目录，以不同名字分别读取、渲染、写盘。每种方案各跑一次。当前预读 39.206 s、882 MiB、CPU 8.81%，Rust 双任务 10.312 s、531 MiB、CPU 24.75%。少等 28.89 s，耗时降低 73.7%。重复素材与文件系统缓存会影响结果，不能代表 36 张不同原片或所有机型。
- 哈希比较固定目标 sRGB 配置，消除进程间 ICC 创建时间差异，所有成品按排序逐一与基准 JPG 比较，覆盖编码结果、ICC 和 EXIF。以上输入均未触发 10 MB 限制。
- 预读和局部替换组使用产品的批量入口，测试进程内允许预读。Python 双任务对照用两个工作线程各自创建控制器，直接执行完整渲染。Rust 双任务中 Python 依次准备参数与文字，最多同时执行两个原生任务。这些场景没有测试 UI 交互。

## 性能来自哪些环节

Python 负责元数据、排版、文字与相机图标、读入压缩文件和写盘。传给 Rust 的是压缩 JPEG、色彩配置、底部文字条和几何参数，返回压缩成品。Python 仍需建立一次白色画布来定位文字，原片解码后的大块 RGB 数据留在原生端。每张图最多使用六个分块线程，各自建立 Little CMS 变换，保留转换到 sRGB 后再缩放的顺序。Rust 直接合成 RGB 画面，省去全尺寸 RGBA 图层和再次打平，编解码调用 libjpeg-turbo。

Rust 单任务组 5 张图的分段中位数为解码 1.020 s，ICC 转换 0.341 s，缩放 0.508 s，合成 0.114 s，编码与元数据封装 0.591 s。分段中位数不具有可加性。与开发版预读相比，单任务总用时缩短 50.7%，双任务缩短 71.9%。与 Python 双任务对照相比，Rust 双任务缩短 62.6%。短期建议聚焦这一预设，普通设备优先单任务，双任务需评估 UI 响应和系统负载。

结果包含并发、内存布局、库调用和算法的共同影响。首轮局部替换的 EXE 体积和启动数据不适用于本轮，本轮还依赖 turbojpeg.dll 和 lcms2.dll。

## 边界

只测试默认浅色布局、无裁切、正常方向、具有可用 ICC 的 RGB JPEG。默认描边 238、阴影边距 80、半径 20，文字须位于照片下方。其他主题、拖动文字、旋转、底片索引和非 JPEG 均未验证。实验写入仅限空临时目录，遇到超过 10 MB 的成品会报错。要接入正式版，先保留现有自动降质量、独占发布、取消与错误报告逻辑，对未支持输入或依赖加载失败回退到现有流程。还需在独立 Windows 环境验证打包、内存压力与依赖许可。

## 复现

在项目根目录、已激活的 Windows x64 Conda 环境中运行。需要上述库及对应导入库、Rust GNU 工具链和项目依赖。先按 [第一轮说明](README.md) 构建局部原型 gt23_lab.dll，供 partial 组使用。以下命令在独立 PowerShell 会话执行。

```powershell
$lab = "experiments/rust_render"
$env:PYTHONPATH = "$PWD;$env:PYTHONPATH"
$env:RUSTFLAGS = "-Lnative=$env:CONDA_PREFIX/Library/lib"
cargo build --manifest-path "native/Cargo.toml" --target-dir "$lab/target" --release --locked --offline --features pipeline
Copy-Item "$lab/target/release/gt23_render.dll" "$lab/pipeline.dll" -Force
python -B "$lab/verify_pipeline.py"
python -B "$lab/pipeline.py"
$env:GT23_FIRST_ONLY = "1"
python -B "$lab/pipeline.py"
$env:GT23_FIRST_ONLY = "0"
$env:GT23_ROLL = "1"
python -B "$lab/pipeline.py"
```
