# v2.6.0-dev 混合导出

Windows x64 本地开发版。打开「边框工具」或「底片索引」正常导出，程序自动选择处理方式，无需安装 Rust 或切换开关。预览沿用原有缩略图缓存和低分辨率渲染。

## 适用范围

- **浅色边框完整导出**。照片长边选 2048、3000 或 4500 px，质量选 85、90、95 或 100。支持保留或移除 EXIF。原片须为正常方向的 RGB JPEG，长边大于目标且不超过 10000 px，最多 5000 万像素，文件不超过 64 MiB。版面需要留出照片描边，文字和图标位于照片下方。Rust 完成 JPEG 解码、ICC 转换、缩放、描边阴影、合成和编码。超过 10 MB 的结果交给原有保存流程，遵循大小限制开关。
- **通用图片处理**。原始尺寸、旋转、裁切、自由构图、移动标题、其他主题及不适合完整导出的图片，复用 Rust 的 JPEG 解码、ICC、方向校正和 Lanczos 缩放。Python 保留主题效果、排版、裁切、EXIF 和最终保存。其他格式由 Pillow 读取并处理色彩和透明度，符合条件的 RGB 缩小操作也使用 Rust。
- **底片索引导出**。135、135HF、6×6、645、6×7 共用通用图片处理。保留按画幅转向、半格居中裁切、6×6 等比适配，以及原有底图、自动排版和坏图重排逻辑。
- 通用处理限制为输入 25 万至 5000 万像素，单边最多 16000 px，输出及缩放中间图最多 5000 万像素。JPEG 文件上限 64 MiB。超限、不支持的模式或原生调用失败时使用 Pillow。
- 通过 Windows 可用物理内存判断是否并行。达到 2 GiB 时最多同时处理两张，低于门槛就不再提前调度下一张。已经启动的计算允许结束。工作线程只返回字节，控制器按顺序检查文件状态、取消标志，再按原有重名规则发布。应用不会覆盖同名文件。
- 使用环境变量 `GT23_DISABLE_NATIVE=1` 可以停用。批量完成回调中的 `accelerated` 只统计完整原生导出的文件数，通用图片处理不计入该字段。加速库为进程内 DLL，加载失败和可恢复的处理错误走 Python，无法隔离进程级崩溃。

## 本机对照记录

同一批 5 张原片，按画幅分别生成一张索引，固定乳剂号。每组先关闭再开启加速各跑一次，单位为秒。5 组 JPG 的 SHA-256 分别一致。素材少于一卷，缓存、内存和照片尺寸都会影响耗时。

| 画幅 | 关闭 | 开启 |
|---|---:|---:|
| 135 | 4.58 | 1.75 |
| 135HF | 4.31 | 1.79 |
| 6×6 | 4.38 | 1.65 |
| 645 | 4.37 | 1.67 |
| 6×7 | 4.56 | 1.70 |

另用一张 4618 × 3079 原片对比四档尺寸、七种主题结合旋转与填充、1:1 零侧边和标题偏移。固定随机种子，13 组 JPEG 文件逐字节相同。测试范围不代表所有输入组合。

## 构建与验证

在仓库根目录使用已激活的 gt23 Conda 环境。已验证 Windows x64、Python 3.11、Pillow 12.0、Rust GNU 1.100.1、libjpeg-turbo 3.1.2 和 Little CMS 2.17。需要 Conda 环境中这两套库的 DLL 和导入库，Rust 部分没有第三方 crate，使用离线构建。常规 `build_gui.bat` 仍可打包纯 Python 版本。

```powershell
python -B native/build.py
python -B -m unittest discover -s tests -v
$env:GT23_REQUIRE_NATIVE = "1"
python -B main.py --self-test
.\build_gui.bat --native
& .\dist\v2.6.0-dev\GT23_Workflow_v2.6.0-dev.exe --self-test
```

源码运行从仓库的 `build/native` 加载，打包版从应用内的 native 目录加载。不要从输入照片目录手动加载 DLL。原生自检要求实际加速一张图片并与 Pillow 的完整 JPG 字节比较。复现历史性能对照见 [实验说明](../experiments/rust_render/PIPELINE.md)，其中数据来自原型，开发版增加了输入校验和安全写盘。

## 依赖声明

This software is based in part on the work of the Independent JPEG Group.

[libjpeg-turbo](notices/libjpeg-turbo.md) · [IJG](notices/README.ijg) · [Little CMS](notices/lcms2.txt)
