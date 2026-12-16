"""Страницы рабочей области."""

from collections import OrderedDict
import dataclasses
import time
import tkinter as tk
from tkinter import filedialog

import customtkinter as ctk
import numpy as np
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PIL import Image, ImageTk

from .. import analysis, plotting
from ..kernels import NF, NT
from ..params import Params
from ..solver import VAR_NAMES
from .theme import c, pal
from .widgets import Flow, Plot, Table, button, check, label, option, segmented

FIELD_ORDER = [13, 2, 1, 3, 4, 5, 6, 7, 8, 9, 12, 14, 15, 16, 11, 10]
FIELD_NAMES = [VAR_NAMES[k] for k in FIELD_ORDER]
FIELD_STYLES = {"Заливка": "fill", "Изолинии": "lines", "Оба": "both"}
PARAM_META = {n: m for n, _, m in Params.field_info()}


def _num(s, default=None):
    try:
        return float(str(s).replace(",", "."))
    except ValueError:
        return default


class Page(ctk.CTkFrame):
    title = ""

    def __init__(self, master, app):
        super().__init__(master, fg_color="transparent")
        self.app = app
        self.grid_columnconfigure(0, weight=1)

    def toolbar(self, row=0):
        fr = Flow(self)
        fr.grid(row=row, column=0, sticky="ew", pady=(0, 8))
        return fr

    def refresh(self):
        pass

    def restyle(self):
        for w in self.__dict__.values():
            if isinstance(w, (Plot, Table)):
                w.restyle()
        self.refresh()

    def colors(self):
        return pal(self.app.mode)

    def field_style_control(self, parent):
        self.style_var = tk.StringVar(value="Заливка")
        segmented(parent, list(FIELD_STYLES), lambda _v: self.refresh(),
                  self.style_var).pack(side="left", padx=8)

    @property
    def field_style(self):
        return FIELD_STYLES[self.style_var.get()]


# ======================================================================
class FieldsPage(Page):
    title = "Поля"

    def __init__(self, master, app):
        super().__init__(master, app)
        tb = self.toolbar()
        self.qty = tk.StringVar(value=FIELD_NAMES[0])
        option(tb, FIELD_NAMES, lambda _v: self.refresh(), self.qty,
               width=230).pack(side="left")
        self.field_style_control(tb)
        self.mirror = tk.BooleanVar(value=True)
        self.stream = tk.BooleanVar(value=True)
        self.labels = tk.BooleanVar(value=False)
        self.meters = tk.BooleanVar(value=False)
        tb2 = self.toolbar(1)
        for t, v in (("Зеркально", self.mirror), ("Линии тока", self.stream),
                     ("Подписи", self.labels), ("Оси в метрах", self.meters)):
            check(tb2, t, v, self.refresh).pack(side="left", padx=(0, 12))
        button(tb2, "CSV", self.export_csv, width=60).pack(side="right")
        button(tb2, "Рисунок…", self.save_fig, width=90).pack(
            side="right", padx=6)
        self.plot = Plot(self, app)
        self.plot.grid(row=2, column=0, sticky="nsew")
        self.grid_rowconfigure(2, weight=1)

    def refresh(self):
        v = self.app.variant
        if v is None:
            self.plot.message("Нажмите «Рассчитать»")
            return
        k = FIELD_ORDER[FIELD_NAMES.index(self.qty.get())]
        p = self.colors()
        f = self.plot.fig
        f.clear()
        ax = f.add_subplot(111)
        try:
            plotting.draw(ax, v, k, style=self.field_style, mirror=self.mirror.get(),
                          stream=self.stream.get(), labels=self.labels.get(),
                          units="m" if self.meters.get() else "mm",
                          fg=p["fg"], wall_color=p["muted"], label=VAR_NAMES[k],
                          colorbar_cb=lambda m, lab: f.colorbar(
                              m, ax=ax, label=lab, shrink=0.85))
        except Exception as e:
            ax.text(0.5, 0.5, "Не удалось построить: %s" % e, ha="center",
                    transform=ax.transAxes)
        ax.set_title("%s — α = %.2f%s" % (VAR_NAMES[k], v.values["ALFA"],
                                           "  (РАСХОДИМОСТЬ)" if v.diverged else ""),
                     fontsize=11)
        self.plot.show()

    def save_fig(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".png", filetypes=[("PNG", "*.png"), ("PDF", "*.pdf"),
                                                ("SVG", "*.svg")])
        if path:
            self.plot.fig.savefig(path, dpi=200,
                                  facecolor=self.plot.fig.get_facecolor())

    def export_csv(self):
        v = self.app.variant
        if v is None:
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".csv", initialfile="variant%d.csv" % v.NVAR,
            filetypes=[("CSV", "*.csv")])
        if not path:
            return
        keys = sorted(VAR_NAMES)
        with open(path, "w", encoding="utf-8-sig") as fh:
            fh.write("I;J;X1, м;X2, м;" + ";".join(VAR_NAMES[k] for k in keys) + "\n")
            for j in range(1, v.grid["JN"] + 1):
                for i in range(1, v.grid["IN"] + 1):
                    vals = [v.X1[i], v.X2[j]] + [v.A[i, j, k] for k in keys]
                    fh.write("%d;%d;" % (i, j) + ";".join("%.6e" % x for x in vals)
                             + "\n")
        self.app.status("Поля сохранены: " + path)


# ======================================================================
class ProfilesPage(Page):
    title = "Профили"
    COMPOSITION = "Состав (все компоненты)"

    def __init__(self, master, app):
        super().__init__(master, app)
        tb = self.toolbar()
        self.mode = tk.StringVar(value="По радиусу")
        segmented(tb, ["По радиусу", "Вдоль оси"], lambda _v: self._mode(),
                  self.mode).pack(side="left")
        self.qty = tk.StringVar(value=VAR_NAMES[NT])
        option(tb, [VAR_NAMES[NT], self.COMPOSITION] +
               [n for n in FIELD_NAMES if n != VAR_NAMES[NT]],
               lambda _v: self.refresh(), self.qty, width=230).pack(
            side="left", padx=8)
        self.allv = tk.BooleanVar(value=True)
        check(tb, "Все варианты", self.allv, self.refresh).pack(side="left")
        tb2 = self.toolbar(1)
        for t, cmd in (("T(r) на выходе", self.p_exit_t),
                       ("T(x) по оси", self.p_axis_t),
                       ("Состав на выходе", self.p_exit_comp)):
            button(tb2, t, cmd, width=140).pack(side="left", padx=(0, 6))
        self.pos_lbl = label(tb2, "", 12, mono=True)
        self.pos_lbl.pack(side="right")
        self.slider = ctk.CTkSlider(tb2, from_=1, to=46, number_of_steps=45,
                                    command=lambda _v: self.refresh(),
                                    button_color=c("accent"),
                                    button_hover_color=c("accent_hover"),
                                    progress_color=c("accent"),
                                    fg_color=c("line"), width=260)
        self.slider.pack(side="right", padx=8)
        self.plot = Plot(self, app)
        self.plot.grid(row=2, column=0, sticky="nsew")
        self.grid_rowconfigure(2, weight=1)
        self._mode()

    def _mode(self):
        v = self.app.variant
        if v is not None:
            n = v.grid["IN"] if self.mode.get() == "По радиусу" else v.grid["JN"]
            cur = int(self.slider.get())
            self.slider.configure(to=n, number_of_steps=max(1, n - 1))
            self.slider.set(min(cur, n) if self.mode.get() == "Вдоль оси" else
                            (cur if cur > 1 else n))
        self.refresh()

    def p_exit_t(self):
        self.mode.set("По радиусу")
        self.qty.set(VAR_NAMES[NT])
        self._mode()
        if self.app.variant is not None:
            self.slider.set(self.app.variant.grid["IN"])
        self.refresh()

    def p_axis_t(self):
        self.mode.set("Вдоль оси")
        self.qty.set(VAR_NAMES[NT])
        self._mode()
        self.slider.set(1)
        self.refresh()

    def p_exit_comp(self):
        self.p_exit_t()
        self.qty.set(self.COMPOSITION)
        self.allv.set(False)
        self.refresh()

    def refresh(self):
        v = self.app.variant
        if v is None:
            self.plot.message("Нет результатов")
            return
        radial = self.mode.get() == "По радиусу"
        n = v.grid["IN"] if radial else v.grid["JN"]
        idx = max(1, min(n, int(round(self.slider.get()))))
        if radial:
            self.pos_lbl.configure(text="сечение i=%d, x = %.2f мм"
                                   % (idx, v.X1[idx] * 1000))
        else:
            self.pos_lbl.configure(text="узел j=%d, r = %.2f мм"
                                   % (idx, v.X2[idx] * 1000))
        p = self.colors()
        f = self.plot.fig
        f.clear()
        ax = f.add_subplot(111)
        variants = (self.app.results.variants if self.allv.get()
                    and self.app.results else [v])
        comp = self.qty.get() == self.COMPOSITION
        series = []
        if comp:
            for n_, (k, name) in enumerate(analysis.SPECIES):
                xs, ys = (analysis.radial_profile(v, k, idx) if radial
                          else analysis.axial_profile(v, k, idx))
                series.append((name, xs * 1000, ys))
            ylabel = "массовая доля"
        else:
            k = FIELD_ORDER[FIELD_NAMES.index(self.qty.get())]
            for vv in variants:
                xs, ys = (analysis.radial_profile(vv, k, min(idx, vv.grid["IN"]))
                          if radial else
                          analysis.axial_profile(vv, k, min(idx, vv.grid["JN"])))
                series.append(("α=%.2f" % vv.values["ALFA"], xs * 1000, ys))
            ylabel = VAR_NAMES[k]
        for n_, (name, xs, ys) in enumerate(series):
            ax.plot(xs, ys, "o-", ms=3, lw=1.6, label=name,
                    color=p["accent"] if len(series) == 1 else
                    plotting.THEMES[self.app.mode]["series"][n_ % 7])
        ax.set_xlabel("r, мм" if radial else "x, мм")
        ax.set_ylabel(ylabel)
        ax.grid(True, alpha=0.25)
        if len(series) > 1:
            ax.legend(fontsize=9)
        ax.set_title(("Профиль по радиусу, x = %.2f мм" % (v.X1[idx] * 1000))
                     if radial else ("Профиль вдоль оси, r = %.2f мм"
                                     % (v.X2[idx] * 1000)), fontsize=11)
        self.plot.show()


# ======================================================================
class ConvergencePage(Page):
    title = "Сходимость"

    def __init__(self, master, app):
        super().__init__(master, app)
        tb = self.toolbar()
        self.key_vars = {}
        for k, t, on in (("psi", "ψ", True), ("T", "T", True), ("CH4", "CH4", False),
                         ("omega", "ω", False)):
            self.key_vars[k] = tk.BooleanVar(value=on)
            check(tb, t, self.key_vars[k], self.refresh).pack(side="left", padx=(0, 10))
        self.allv = tk.BooleanVar(value=False)
        check(tb, "Все варианты", self.allv, self.refresh).pack(side="left", padx=10)
        self.verdict = label(self, "", 12, anchor="w", justify="left",
                             wraplength=900)
        self.verdict.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.plot = Plot(self, app)
        self.plot.grid(row=2, column=0, sticky="nsew")
        self.grid_rowconfigure(2, weight=1)

    def refresh(self):
        v = self.app.variant
        if v is None or not v.history:
            self.plot.message("Нет данных о сходимости")
            self.verdict.configure(text="")
            return
        variants = self.app.results.variants if self.allv.get() else [v]
        keys = [k for k, var in self.key_vars.items() if var.get()] or ["psi"]
        f = self.plot.fig
        f.clear()
        ax = f.add_subplot(111)
        plotting.draw_convergence(ax, variants, keys=keys,
                                  colors=plotting.THEMES[self.app.mode]["series"])
        ax.legend(fontsize=8, ncol=2)
        ax.set_title("Изменение величин за одну итерацию", fontsize=11)
        self.plot.show()
        lines = []
        for vv in variants:
            h = vv.history
            # медиана за последние 100 итераций: разовые скачки (узел
            # однажды переходит порог воспламенения) не в счёт
            tail = slice(-100, None)
            last = {k: float(np.nanmedian(np.asarray(h[k])[tail])) for k in
                    ("psi", "T", "CH4")}
            ok = last["psi"] < 1e-4 and last["T"] < 1e-3 and not vv.diverged
            lines.append(
                "α=%.2f: за итерацию (медиана последних 100) ψ меняется на %.1e, "
                "T на %.1e, CH4 на %.1e  →  %s" % (
                    vv.values["ALFA"], last["psi"], last["T"], last["CH4"],
                    "РАСХОДИМОСТЬ" if vv.diverged else
                    ("установился" if ok
                     else "не установился - увеличьте число итераций Nит")))
        self.verdict.configure(
            text="\n".join(lines) +
            "\nКритерий: ψ < 10⁻⁴ и T < 10⁻³ (отн. изменение за итерацию). "
            "Сколько итераций нужно - «Итераций до установления Nуст» в "
            "разделе «Сетка и итерации».")


# ======================================================================
class AnimationPage(Page):
    title = "Анимация"
    CACHE_BYTES = 64 * 1024 * 1024

    def __init__(self, master, app, first_row=0):
        super().__init__(master, app)
        tb = self.toolbar(first_row)
        self.qty = tk.StringVar(value=VAR_NAMES[NT])
        option(tb, FIELD_NAMES, lambda _v: self._calc_range(), self.qty,
               width=230).pack(side="left")
        self.field_style_control(tb)
        self.play_btn = button(tb, "▶  Пуск", self.toggle, width=100)
        self.play_btn.pack(side="left", padx=8)
        self.fps = tk.StringVar(value="8 кадр/с")
        option(tb, ["4 кадр/с", "8 кадр/с", "15 кадр/с"], None, self.fps,
               width=110).pack(side="left")
        button(tb, "Сохранить GIF", self.save_gif, width=130).pack(side="right")
        tb2 = self.toolbar(first_row + 1)
        self.slider = ctk.CTkSlider(tb2, from_=0, to=1, number_of_steps=1,
                                    command=self._seek,
                                    button_color=c("accent"),
                                    button_hover_color=c("accent_hover"),
                                    progress_color=c("accent"), fg_color=c("line"))
        self.slider.pack(side="left", fill="x", expand=True)
        self.frame_lbl = label(tb2, "", 12, mono=True, width=250)
        self.frame_lbl.pack(side="right")
        self.viewport = tk.Frame(self, borderwidth=0)
        self.viewport.grid(row=first_row + 2, column=0, sticky="nsew")
        self.image = tk.Label(self.viewport, borderwidth=0, wraplength=500)
        self.image.place(relx=0.5, rely=0.5, anchor="center")
        self.figure = Figure(dpi=96)
        self.canvas = FigureCanvasAgg(self.figure)
        self._images = OrderedDict()
        self._image_key = None
        self._displayed_image = None
        self._refresh_job = None
        self.viewport.bind("<Configure>", lambda _e: self._schedule_refresh(100))
        self.bind("<Unmap>", lambda _e: self.pause())
        self.grid_rowconfigure(first_row + 2, weight=1)
        self.playing = False
        self.vrange = None
        self.limits = None
        self._last_source = None
        self._timer = None

    def frame_source(self):
        return self.app.variant

    def frame_count(self, source):
        return len(source.snapshots) if source is not None else 0

    def frame(self, source, index):
        iteration, fields = source.snapshots[index]
        label = "итерация %d / %d" % (iteration, source.NITER)
        return source, fields, label, None

    def empty_message(self):
        return ("Нет кадров. Задайте «Кадр анимации каждые N итераций» "
                "и пересчитайте.")

    def _calc_range(self):
        source = self.frame_source()
        k = FIELD_ORDER[FIELD_NAMES.index(self.qty.get())]
        vals = []
        xmax = rmax = 0.0
        for i in range(self.frame_count(source)):
            v, fields, _, _ = self.frame(source, i)
            if v is not None:
                outline = plotting.outline(v, 1000.0)
                xmax = max(xmax, max(x for x, _ in outline))
                rmax = max(rmax, max(r for _, r in outline))
                Z = fields[1:v.grid["IN"] + 1, 1:v.grid["JN"] + 1, k].T
                z = Z[~plotting.node_mask(v) & np.isfinite(Z)]
                if z.size:
                    vals.append(z)
        self.limits = (xmax, 1.12 * rmax) if xmax and rmax else None
        self.vrange = None
        if vals:
            lo, hi = np.percentile(np.concatenate(vals), [0.5, 99.5])
            if hi <= lo:
                lo = min(z.min() for z in vals)
                hi = max(z.max() for z in vals)
            if hi > lo:
                self.vrange = (float(lo), float(hi))
        self.refresh()

    def _draw_frame(self, fig, frame, k, style, mode, vrange, limits):
        v, fields, caption, error = frame
        fig.clear()
        ax = fig.add_subplot(111)
        if v is None:
            ax.set_axis_off()
            ax.text(0.5, 0.5, error, ha="center", va="center", wrap=True,
                    transform=ax.transAxes)
            ax.set_title(caption)
            return
        p = pal(mode)
        vv = dataclasses.replace(v, A=fields.astype(float, copy=False))
        plotting.draw(ax, vv, k, style=style, fg=p["fg"], wall_color=p["muted"],
                      vrange=vrange, label=VAR_NAMES[k], labels=style == "lines",
                      colorbar_cb=lambda m, lab: fig.colorbar(
                          m, ax=ax, label=lab, shrink=0.85))
        if limits is not None:
            xmax, rmax = limits
            ax.set_xlim(0, xmax)
            ax.set_ylim(-rmax, rmax)
        ax.set_title("%s, α = %.2f — %s" %
                     (VAR_NAMES[k], v.values["ALFA"], caption), fontsize=11)

    def _seek(self, _value):
        if self.playing:
            self.pause()
        self._schedule_refresh(25)

    def _schedule_refresh(self, delay):
        if self._refresh_job is None:
            self._refresh_job = self.after(delay, self.refresh)

    def refresh(self):
        if self._refresh_job is not None:
            self.after_cancel(self._refresh_job)
            self._refresh_job = None
        source = self.frame_source()
        count = self.frame_count(source)
        if not count:
            self._last_source = None
            self.pause()
            self._images.clear()
            self._displayed_image = None
            self.viewport.configure(bg=self.colors()["card"])
            self.image.configure(image="", text=self.empty_message(),
                                 bg=self.colors()["card"], fg=self.colors()["fg"])
            self.frame_lbl.configure(text="")
            return
        if self._last_source is not source:
            self.pause()
            self._last_source = source
            self._images.clear()
            self.slider.configure(to=max(1, count - 1),
                                  number_of_steps=max(1, count - 1))
            self.slider.set(self.initial_frame(count))
            self._calc_range()
            return
        index = max(0, min(int(round(self.slider.get())), count - 1))
        frame = self.frame(source, index)
        self.frame_lbl.configure(text=frame[2])
        k = FIELD_ORDER[FIELD_NAMES.index(self.qty.get())]
        width, height = self.viewport.winfo_width() - 12, self.viewport.winfo_height() - 12
        if width < 100 or height < 100:
            return
        mode, style = self.app.mode, self.field_style
        key = (width, height, k, mode, style, self.vrange)
        if key != self._image_key:
            self._images.clear()
            self._image_key = key
            self.viewport.configure(bg=self.colors()["card"])
        if index not in self._images:
            self.figure.set_size_inches(width / self.figure.dpi, height / self.figure.dpi)
            self._draw_frame(self.figure, frame, k, style, mode, self.vrange, self.limits)
            plotting.style(self.figure, mode)
            self.figure.subplots_adjust(left=0.11, right=0.94, bottom=0.15, top=0.87)
            self.canvas.draw()
            rendered = Image.frombuffer("RGBA", self.canvas.get_width_height(),
                                        self.canvas.buffer_rgba(), "raw", "RGBA", 0, 1)
            photo = ImageTk.PhotoImage(rendered, master=self.image)
            max_frames = max(1, self.CACHE_BYTES // (width * height * 4))
            while len(self._images) >= max_frames:
                self._images.popitem(last=False)
            self._images[index] = photo
        self._images.move_to_end(index)
        self._displayed_image = self._images[index]
        self.image.configure(image=self._displayed_image, text="")

    def initial_frame(self, count):
        return count - 1

    def pause(self):
        if self._timer is not None:
            self.after_cancel(self._timer)
            self._timer = None
        self.playing = False
        self.play_btn.configure(text="▶  Пуск")

    def toggle(self):
        if self.playing:
            self.pause()
        elif self.frame_count(self.frame_source()) > 1:
            self.playing = True
            self.play_btn.configure(text="❚❚  Пауза")
            self._tick()

    def _tick(self):
        self._timer = None
        count = self.frame_count(self.frame_source())
        if not count or not self.winfo_ismapped():
            self.pause()
            return
        start = time.monotonic()
        self.slider.set((int(round(self.slider.get())) + 1) % count)
        self.refresh()
        if self.playing:
            fps = int(self.fps.get().split()[0])
            delay = int(1000 * (1 / fps - (time.monotonic() - start)))
            self._timer = self.after(max(8, delay), self._tick)

    def save_gif(self):
        source = self.frame_source()
        count = self.frame_count(source)
        if not count:
            return
        path = filedialog.asksaveasfilename(defaultextension=".gif",
                                            filetypes=[("GIF", "*.gif")])
        if not path:
            return
        k = FIELD_ORDER[FIELD_NAMES.index(self.qty.get())]
        self.pause()
        limits = self.limits
        vrange, mode, style = self.vrange, self.app.mode, self.field_style
        fps = int(self.fps.get().split()[0])

        def job(progress, cancel):
            from matplotlib.animation import PillowWriter
            fig = Figure(figsize=(8, 4.2), dpi=100)
            writer = PillowWriter(fps=fps)
            with writer.saving(fig, path, dpi=100):
                for n in range(count):
                    self._draw_frame(fig, self.frame(source, n), k, style, mode,
                                     vrange, limits)
                    plotting.style(fig, mode)
                    fig.tight_layout()
                    writer.grab_frame()
                    progress((n + 1) / count, "GIF: кадр %d из %d" % (n + 1, count))
                    if cancel():
                        break
            return path

        self.app.run_task(job, lambda p: self.app.status("GIF сохранён: " + p),
                          "Сохранение GIF")


# ======================================================================
class GeometryPage(Page):
    title = "Геометрия"

    def __init__(self, master, app):
        super().__init__(master, app)
        tb = self.toolbar()
        self.grid_v = tk.BooleanVar(value=True)
        self.dims_v = tk.BooleanVar(value=True)
        self.mirror = tk.BooleanVar(value=False)
        for t, v in (("Сетка", self.grid_v), ("Размеры", self.dims_v),
                     ("Зеркально", self.mirror)):
            check(tb, t, v, self.refresh).pack(side="left", padx=(0, 12))
        label(tb, "Схема обновляется сразу при изменении параметров слева",
              11, muted=True).pack(side="right")
        self.info_lbl = label(self, "", 12, anchor="w", justify="left",
                          wraplength=900)
        self.info_lbl.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        self.plot = Plot(self, app)
        self.plot.grid(row=2, column=0, sticky="nsew")
        self.grid_rowconfigure(2, weight=1)

    def refresh(self):
        pv, msgs = self.app.preview, self.app.preview_msgs
        p = self.colors()
        if pv is None:
            self.plot.message("Геометрия задана с ошибкой:\n" + "\n".join(msgs))
            self.info_lbl.configure(text="")
            return
        f = self.plot.fig
        f.clear()
        ax = f.add_subplot(111)
        plotting.draw_geometry(ax, pv, grid=self.grid_v.get(),
                               dims=self.dims_v.get(), mirror=self.mirror.get(),
                               fg=p["fg"], accent=p["accent"],
                               gridcolor=p["muted"])
        ax.set_title("Камера и расчётная сетка %d × %d узлов (первый вариант)"
                     % (pv.grid["IN"], pv.grid["JN"]), fontsize=11)
        self.plot.show()
        g, X1, X2 = pv.grid, pv.X1 * 1000, pv.X2 * 1000
        dx = np.diff(X1[1:g["IN"] + 1])
        dr = np.diff(X2[1:g["JN"] + 1])
        txt = ("Интервалов по длине: предкамера %d, цилиндр %d, конус %d, "
               "выход %d; по радиусу %d. Шаг по x от %.2f до %.2f мм, по r от %.2f до %.2f мм. "
               "Критическое сечение: узел %d по радиусу, %d по длине." % (
                   g["IC2"] - 1, g["IC1"] - g["IC2"], g["IC"] - g["IC1"],
                   g["IN"] - g["IC"], g["JN"] - 1, dx.min(), dx.max(),
                   dr.min(), dr.max(), g["JC"], g["IC"]))
        if msgs:
            txt += "\n⚠ " + "\n⚠ ".join(msgs)
        self.info_lbl.configure(text=txt, text_color=c("danger") if msgs else c("fg"))
