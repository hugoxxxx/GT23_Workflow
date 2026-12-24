# v2.6.0-dev 混合导出

Windows x64 本地开发版。打开「边框工具」，选浅色主题、照片长边 4500 px，批量导出时程序自动判断每张照片能否加速。无需额外安装 Rust。单张导出也走同一批量入口。界面预览、底片索引、用户预设和元数据管理仍沿用原有代码。

## 适用范围

- RGB JPEG，正常方向，长边大于 4500 且不超过 10000 像素，最多 5000 万像素，输入文件不超过 64 MiB。可以带 ICC，也可以不带。
- 质量 85、90、95 或 100，支持保留或移除 EXIF。文字与图标由现有排版器绘制。浅色画布需要留出照片描边，文字不能覆盖照片或边线。
- 旋转、裁切、拖动标题、齿孔、非标准画布或其他主题等不符合条件的图片交还 Pillow。原生端返回错误或编码结果超过 10,000,000 字节也交还 Pillow，沿用原本的大小限制开关和质量搜索。
- 通过 Windows 可用物理内存判断是否并行。达到 2 GiB 时最多同时处理两张，低于门槛就不再提前调度下一张。已经启动的计算允许结束。工作线程只返回字节，控制器按顺序检查文件状态、取消标志，再按原有重名规则发布。应用不会覆盖同名文件。
- 使用环境变量 `GT23_DISABLE_NATIVE=1` 可以停用。批量完成回调中的 `accelerated` 为实际由原生引擎生成并保存的文件数。加速库为进程内 DLL，加载失败和可恢复的处理错误走 Python，无法隔离进程级崩溃。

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
