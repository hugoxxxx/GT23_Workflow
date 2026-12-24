"""Build the optional Windows engine from the active Conda environment."""
import ctypes
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
LIB = Path(sys.prefix) / "Library"
OUT = ROOT / "build" / "native"


def build():
    if sys.platform != "win32" or ctypes.sizeof(ctypes.c_void_p) != 8:
        raise SystemExit("Windows x64 required")
    target = ROOT / "build" / "cargo"
    env = dict(os.environ, CARGO_NET_OFFLINE="true")
    # Cargo's plain RUSTFLAGS splits paths containing spaces.
    env["CARGO_ENCODED_RUSTFLAGS"] = f"-Lnative={LIB / 'lib'}"
    subprocess.run(["cargo", "build", "--manifest-path", str(ROOT / "native/Cargo.toml"),
                    "--target-dir", str(target), "--features", "pipeline",
                    "--release", "--locked", "--offline"], check=True, env=env)
    OUT.mkdir(parents=True, exist_ok=True)
    for filename in ("turbojpeg.dll", "lcms2.dll"):
        shutil.copy2(LIB / "bin" / filename, OUT / filename)
    dll = OUT / "gt23_render.dll"
    shutil.copy2(target / "release" / dll.name, dll)
    engine = ctypes.CDLL(str(dll))
    for name in ("gt23_light_v2", "gt23_pixels_v1"):
        getattr(engine, name)
    print("Validated", dll)


if __name__ == "__main__":
    build()
