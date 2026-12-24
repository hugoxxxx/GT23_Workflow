# -*- coding: utf-8 -*-
"""
EN: GUI entry point for GT23 Film Workflow (tkinter version)
CN: GT23 胶片工作流 GUI 入口（tkinter版本）
"""

import sys
import os
import tkinter as tk
import ttkbootstrap as ttk
import shutil
from gui.main_window import MainWindow, detect_system_language
from version import get_version_string
from core.renderer import bootstrap_logos
from utils.config_manager import config_manager


def main():
    """
    EN: Main function - initialize and run GUI application
    CN: 主程序 - 初始化并运行 GUI 应用程序
    """
    # EN: Set unique AppUserModelID to ensure taskbar shows the custom icon (Windows only)
    # CN: 设置唯一的 AppUserModelID，确保任务栏显示自定义图标而非 Python 图标（仅限 Windows）
    try:
        from ctypes import windll
        my_appid = "hugoxxxx.GT23.Workflow.v2"
        windll.shell32.SetCurrentProcessExplicitAppUserModelID(my_appid)
    except Exception:
        pass

    # EN: Detect system language / CN: 检测系统语言
    _lang = detect_system_language()
    ver = get_version_string()
    _title = f"GT23 胶片工作流 {ver}" if _lang == "zh" else f"GT23 Film Workflow {ver}"
    
    # --- EN: ADAPTIVE WINDOW SIZING & DPI AWARENESS (#1, #2) ---
    # CN: 智能窗口自适应与 DPI 感知 (清单 #1, #2)
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1) # EN: Enable DPI awareness / CN: 开启原生 DPI 感知
    except Exception:
        pass

    # EN: Create application window / CN: 创建应用窗口
    app = ttk.Window(
        title=_title,
        themename="litera",
        resizable=(True, True)
    )

    if "--self-test" in sys.argv:
        app.withdraw()
    screen_w = app.winfo_screenwidth()
    screen_h = app.winfo_screenheight()
    aspect_ratio = screen_w / screen_h
    
    # EN: Logic: Maximize on regular screens, fixed center on ultrawide
    # CN: 逻辑：常规屏幕默认最大化，带鱼屏（比例 > 2.1）保持 1400x1050 居中
    if aspect_ratio > 2.1:
        # EN: Ultrawide detected - Use professional fixed size
        # CN: 检测到带鱼屏 - 使用固定比例窗口
        win_w = min(1400, int(screen_w * 0.6))
        win_h = min(1050, int(screen_h * 0.8))
        
        # EN: Manual centering calculation / CN: 手动高精度居中计算
        app.update_idletasks()
        x = (screen_w - win_w) // 2
        y = (screen_h - win_h) // 2
        app.geometry(f"{win_w}x{win_h}+{x}+{y}")
        print(f"CN: [!] 检测到超宽屏 (比例 {aspect_ratio:.2f})，已切换至居中模式: {win_w}x{win_h}")
    else:
        # EN: Regular screen - Maximize by default (#1)
        # CN: 常规屏幕 - 默认最大化
        if '--self-test' not in sys.argv:
            app.state('zoomed')
        print(f"CN: [OK] 常规屏幕已激活默认最大化模式")

    # EN: Set window icon (Original PNG source, System-compliant buffer scale)
    # CN: 设置窗口图标（坚持原始 PNG 源，仅在内存中进行系统级兼容性缩放）
    try:
        if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
            base_path = sys._MEIPASS  # type: ignore[attr-defined]
        elif getattr(sys, 'frozen', False):
            base_path = os.path.dirname(sys.executable)
        else:
            base_path = os.path.dirname(os.path.abspath(__file__))
        
        png_path = os.path.join(base_path, 'assets', 'GT23_Icon.png')
        
        if os.path.exists(png_path):
            try:
                from PIL import Image, ImageTk
                # EN: Windows GDI+ requires a standard buffer size (max 256px) for title bar display.
                # CN: Windows GDI+ 子系统要求标题栏图标缓冲区不大于 256px，否则会导致静默加载失败。
                img_pil = Image.open(png_path)
                # EN: Only scale in memory for the display buffer, never modify the original file.
                # CN: 仅在内存中进行显示缓冲区的适配缩放，绝不修改原始 2400px 素材文件。
                img_buff = img_pil.resize((256, 256), Image.Resampling.LANCZOS)
                img = ImageTk.PhotoImage(img_buff)
                
                # EN: Force update the window with the compatibility buffer
                # CN: 强制以系统兼容的缓冲区更新窗口图标
                app.iconphoto(True, img)
                try:
                    app.wm_iconphoto(True, img) # type: ignore[attr-defined]
                except Exception:
                    pass
                
                # EN: Critical - persist reference / CN: 必须保持硬引用防止 GC
                app._icon_photo = img # type: ignore[attr-defined]
                print(f"CN: [OK] 已成功激活原始图标 (系统兼容模式): {img_pil.size[0]}px -> 256px")
            except Exception as e:
                print(f"CN: [!] 兼容性加载失败 (PIL): {e}")
                try:
                    img = tk.PhotoImage(file=png_path)
                    app.iconphoto(True, img)
                    app._icon_photo = img # type: ignore[attr-defined]
                except Exception:
                    pass
        else:
            print(f"CN: [!] 未找到图标文件: {png_path}")
    except Exception as e:
        print(f"CN: [!] 图标子系统异常: {e}")
    
    # EN: Ensure working folders exist / CN: 确保工作文件夹存在
    try:
        if getattr(sys, 'frozen', False):
            working_dir = os.path.dirname(sys.executable)
        else:
            working_dir = os.getcwd()

        photos_in = os.path.join(working_dir, 'photos_in')
        photos_out = os.path.join(working_dir, 'photos_out')
        os.makedirs(photos_in, exist_ok=True)
        os.makedirs(photos_out, exist_ok=True)
        
        # EN: Bootstrap logos early / CN: 尽早引导并释放 Logo 资源
        bootstrap_logos()
        # EN: Bootstrap configs / CN: 引导并释放默认配置文件
        bootstrap_configs()
    except Exception as e:
        # EN: LOGGING (#6) / CN: 增加基本异常记录
        print(f"CN: [!] 核心资源引导失败: {e}")

    # EN: Initialize main window / CN: 初始化主窗口
    window = MainWindow(app)
    if "--self-test" in sys.argv:
        app.withdraw()
        from tempfile import TemporaryDirectory
        from core.io.photos import EXTENSIONS
        from PIL import Image
        with TemporaryDirectory() as folder:
            path = os.path.join(folder, "test.jpg")
            Image.new("RGB", (180, 120), "gray").save(path)
            controller = window.border_panel.controller
            for panel in (window.border_panel, window.contact_panel):
                names = dict(panel.film_list)
                if (names.get("CineStill 800T") != "CineStill 800T" or
                        names.get("HARMAN Phoenix II 200 · 蓝凤凰") != "HARMAN Phoenix II 200"):
                    raise RuntimeError("胶片库自检失败")
            cfg = {"target_ratio": "4:5", "exif": {"Model": "GT23"}}
            for suffix in EXTENSIONS:
                sample = os.path.join(folder, "sample" + suffix)
                Image.new("RGB", (160, 120), "teal").save(sample)
                result, _ = controller._render(sample, {"export_edge": 0, "keep_exif": False},
                                               folder, [], 0, 1, (0, 1))
                with Image.open(os.path.join(folder, result)) as check:
                    if check.format != "JPEG" or check.getexif() or not check.info.get("icc_profile"):
                        raise RuntimeError(f"分享导出失败 {suffix}")
            if os.getenv("GT23_REQUIRE_NATIVE") == "1":
                from pathlib import Path
                from core.io.saver import SRGB
                from core.io import native_pixels
                from gui.controllers.border_controller import BorderController

                source = Path(folder) / "native.jpg"
                Image.new("RGB", (4600, 1600), "teal").save(source, icc_profile=SRGB)
                reports = []
                probe = BorderController(complete_callback=reports.append)
                try:
                    previous = os.environ.get("GT23_DISABLE_NATIVE")
                    os.environ["GT23_DISABLE_NATIVE"] = "1"
                    try:
                        reference, _ = probe._render(str(source), {}, folder, [], 0, 1, (0, 1))
                    finally:
                        if previous is None:
                            os.environ.pop("GT23_DISABLE_NATIVE", None)
                        else:
                            os.environ["GT23_DISABLE_NATIVE"] = previous
                    with Image.open(source) as sample:
                        slot = native_pixels.decode(sample, (180, 240), 90, fit=True)
                        if slot is None or slot.getpixel((90, 120)) != sample.getpixel((0, 0)):
                            raise RuntimeError("Rust 索引自检失败")
                    dest = Path(folder) / "native"
                    probe.run_batch(dest, {}, [], ([str(source)], {}))
                    if (reports[-1]["accelerated"] != 1 or
                            (dest / reference).read_bytes() != (Path(folder) / reference).read_bytes()):
                        raise RuntimeError("Rust JPEG 自检失败")
                finally:
                    probe.preview_pool.shutdown()
            preview, report = controller._render(path, cfg, None, [], 0, 1, (0, 1))
            name, _ = controller._render(path, cfg, folder, [], 0, 1, (0, 1))
            with Image.open(os.path.join(folder, name)) as out:
                if (out.size != report["geometry"]["output"] or out.width * 5 != out.height * 4
                        or out.getexif().get(272) != "GT23" or preview.width < 100):
                    raise RuntimeError("预览、成品尺寸或 EXIF 自检失败")
        app.destroy()
        return

    # EN: Final Centering for Ultrawide (#2)
    # CN: 针对带鱼屏的最终居中修正 (#2)
    if aspect_ratio > 2.1:
        app.update_idletasks()
        # EN: Use established win_w/win_h from above or recalculate
        cur_w = app.winfo_width()
        cur_h = app.winfo_height()
        x = (screen_w - cur_w) // 2
        y = (screen_h - cur_h) // 2
        app.geometry(f"+{x}+{y}")
    
    # EN: Start event loop / CN: 启动事件循环
    app.mainloop()


def bootstrap_configs():
    """
    EN: Export internal config JSONs to GT23_Assets/config on the first run.
    CN: 首次运行时，将内置配置 JSON 释放到 GT23_Assets/config 目录。
    """
    # 1. EN: Determine external config dir / CN: 确定外部配置目录
    ext_config_dir = config_manager.get_managed_path("config")
    os.makedirs(ext_config_dir, exist_ok=True)
    
    # 2. EN: Determine internal source dir / CN: 确定内部源目录
    if getattr(sys, 'frozen', False):
        int_base = sys._MEIPASS
    else:
        # main.py is in root
        int_base = os.path.dirname(os.path.abspath(__file__))
    
    int_config_dir = os.path.join(int_base, "config")
    
    # 3. EN: Export missing files / CN: 释放缺失的文件
    exported = []
    for filename in ['layouts.json', 'films.json', 'contact_layouts.json']:
        src = os.path.join(int_config_dir, filename)
        dst = os.path.join(ext_config_dir, filename)
        if os.path.exists(src) and not os.path.exists(dst):
            try:
                shutil.copy2(src, dst)
                exported.append(filename)
            except Exception:
                pass
    
    if exported:
        print(f"CN: [OK] 已释放默认配置到 GT23_Assets/config: {', '.join(exported)}")

if __name__ == "__main__":
    main()
