"""Windows only. Build disposable copies with identical startup instrumentation."""
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path.cwd()
LAB = Path(__file__).resolve().parent


def build(folder, native):
    folder.mkdir()
    src = (ROOT / "main.py").read_text("utf-8")
    hook = "    window = MainWindow(app)"
    assert src.count(hook) == 1
    prefix = "    import bridge\n    bridge.install()\n" if native else ""
    src = src.replace(hook, prefix + hook + """
    if "--lab-start" in sys.argv:
        import time
        app.update_idletasks()
        with open(sys.executable + ".ready", "w") as signal:
            signal.write(str(time.perf_counter()))
        app.destroy()
        return
""")
    src = src.replace("    main()\n", """    if "--lab-start" in sys.argv:
        sys.argv.append("--self-test")
    main()
""")
    assert 'sys.argv.append("--self-test")' in src
    entry = folder / "entry.py"
    entry.write_text(src, "utf-8")
    spec = (ROOT / "build.spec").read_text("utf-8")
    spec = spec.replace("['main.py']", repr([str(entry)]))
    spec = spec.replace("pathex=[]", "pathex=" + repr([str(ROOT), str(LAB)]))
    spec = spec.replace("name=f'GT23_Workflow_{version.get_version_string()}'", "name='probe'")
    spec = spec.replace("icon='assets/GT23_Icon.ico'", "icon=" + repr(str(ROOT / "assets/GT23_Icon.ico")))
    extra = [(str(LAB / "gt23_lab.dll"), ".")] if native else []
    spec = spec.replace("a = Analysis(", f"""
datas = [(os.path.abspath(src), dst) for src, dst in datas]
binary_overrides.extend({extra!r})
a = Analysis(""")
    script = folder / "probe.spec"
    script.write_text(spec, "utf-8")
    subprocess.run([sys.executable, "-B", "-m", "PyInstaller", "--noconfirm",
                    "--log-level", "WARN", "--distpath", str(folder),
                    "--workpath", str(folder / "build"), str(script)], check=True)
    exe = folder / "probe.exe"
    print(folder.name, exe.stat().st_size, flush=True)
    return exe


def measure(root):
    exes = [build(root / name, i) for i, name in enumerate(("base", "rust"))]
    env = os.environ.copy()
    for name in ("CONDA_PREFIX", "PYTHONPATH", "CARGO_HOME", "RUSTUP_HOME"):
        env.pop(name, None)
    env["PATH"] = os.path.expandvars(r"%SystemRoot%\System32;%SystemRoot%")
    times = {exe: [] for exe in exes}
    for exe in exes:
        subprocess.run([exe, "--self-test"], cwd=exe.parent, env=env, check=True, timeout=90)
    for i in range(5):
        for exe in exes[::(-1 if i % 2 else 1)]:
            start = time.perf_counter()
            subprocess.run([exe, "--lab-start"], cwd=exe.parent, env=env, check=True, timeout=45)
            signal = Path(str(exe) + ".ready")
            times[exe].append(round(1000 * (float(signal.read_text()) - start)))
            signal.unlink()
    for exe, values in times.items():
        print(exe.parent.name, values, statistics.median(values))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        measure(Path(temp))
