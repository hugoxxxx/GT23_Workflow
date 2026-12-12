"""Shared manual film picker actions for the border and index panels."""
from tkinter import messagebox, simpledialog
import ttkbootstrap as ttk


class FilmControls(ttk.Frame):
    def __init__(self, parent, panel):
        super().__init__(parent)
        self.panel = panel
        self.save = ttk.Button(self, command=self.add, bootstyle="dark-outline", padding=(6, 2))
        self.save.pack(side="left", padx=3)
        self.remove = ttk.Button(self, command=self.delete, bootstyle="dark-outline", padding=(6, 2))
        self.remove.pack(side="left")
        self.save.configure(state="disabled")
        self.remove.configure(state="disabled")
        self.update_language()

    def update_language(self):
        zh = self.panel.lang == "zh"
        self.save.configure(text="新增" if zh else "Add")
        self.remove.configure(text="删除" if zh else "Delete")

    def connect(self, controller, refresh):
        self.controller = controller
        self.refresh = refresh
        self.save.configure(state="normal")
        self.remove.configure(state="normal")

    def add(self):
        p = self.panel
        zh = p.lang == "zh"
        title = "自定义胶片" if zh else "Custom film"
        value = p.film_combo.get().strip()
        if value.startswith("--") or value in dict(p.film_list):
            value = ""
        name = simpledialog.askstring(title, "胶片名称（用于边框和索引）" if zh else
                                      "Film name for borders and contact sheets",
                                      initialvalue=value, parent=self)
        if name is None:
            return
        name = name.strip()
        try:
            self.controller.save_film(name)
        except (ValueError, OSError) as exc:
            messagebox.showerror(title, str(exc), parent=self)
            return
        self.refresh()
        p.film_combo.set(name)
        p.auto_detect_var.set(False)
        p.on_auto_detect_changed()

    def delete(self):
        p = self.panel
        zh = p.lang == "zh"
        title = "删除自定义胶片" if zh else "Remove custom film"
        name = p.film_combo.get()
        if p.auto_detect_var.get() or name not in self.controller.user_presets["films"]:
            messagebox.showinfo(title, "请先关闭自动识别并选中自定义胶片。" if zh else
                                "Turn off auto detection and select a custom film.", parent=self)
            return
        prompt = (f"从两页的列表中移除「{name}」？已设置的照片和预设不变。" if zh else
                  f"Remove {name} from both lists? Photos and presets will keep the name.")
        if messagebox.askyesno(title, prompt, parent=self):
            try:
                self.controller.delete_film(name)
            except OSError as exc:
                messagebox.showerror(title, str(exc), parent=self)
                return
            self.refresh()

    def update_values(self):
        self.update_language()
        combo = self.panel.film_combo
        old = combo.get()
        placeholder = "-- 请选择胶片 --" if self.panel.lang == "zh" else "-- Select Film --"
        combo["values"] = [placeholder] + [label for label, _ in self.panel.film_list]
        combo.set(placeholder if not old or old.startswith("--") else old)
