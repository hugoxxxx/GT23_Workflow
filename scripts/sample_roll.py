"""临时生成整卷测试照片，退出时清理副本。"""

import argparse
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory


SAMPLES = Path(__file__).resolve().parents[1] / "assets" / "samples"
FORMATS = {
    "135": ("135_69_L.jpg", 36),
    "645": ("4433_645_68_L.jpg", 16),
    "66": ("66.jpg", 12),
    "67": ("67_L.jpg", 10),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("format", choices=FORMATS, help="画幅")
    parser.add_argument("count", nargs="?", type=int, help="照片数量，默认按整卷生成")
    args = parser.parse_args()
    name, default_count = FORMATS[args.format]
    count = default_count if args.count is None else args.count
    if count < 1:
        parser.error("照片数量必须大于零")

    source = SAMPLES / name
    with TemporaryDirectory(prefix="GT23-samples-") as folder:
        if source.stat().st_size * count > shutil.disk_usage(folder).free:
            parser.error("临时目录所在磁盘空间不足")
        width = max(2, len(str(count)))
        for index in range(1, count + 1):
            shutil.copyfile(source, Path(folder) / f"photo_{index:0{width}d}.jpg")
        print(f"请在「底片索引」中选择以下文件夹（共 {count} 张）")
        print(folder)
        input("测试结束后按回车清理临时副本。")


if __name__ == "__main__":
    main()
