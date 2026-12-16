"""Запуск окна программы (нужен дисплей: в CI - xvfb-run)."""
import os
import time

import pytest

tk = pytest.importorskip("tkinter")
pytest.importorskip("customtkinter")


def _display_ok():
    try:
        r = tk.Tk()
        r.destroy()
        return True
    except tk.TclError:
        return False


pytestmark = pytest.mark.skipif(not _display_ok(), reason="нет дисплея")


def test_app_all_pages(tmp_path):
    from metan.app.main import PAGES, App
    app = App("light")
    try:
        app.outdir.set(str(tmp_path))
        app.sidebar.vars["NVARM"].set("2")
        app.sidebar.vars["NMAX"].set("40")
        app.update()
        app.run()
        t0 = time.time()
        while app.busy and time.time() - t0 < 300:
            app.update()
            time.sleep(0.05)
        app.update()
        assert app.results is not None
        assert os.path.exists(tmp_path / "shi10.dat")
        assert os.path.exists(tmp_path / "shi20.dat")
        for P in PAGES:
            app.show_page(P.title)
            app.update()
        app.toggle_theme()
        app.update()
        app.select_variant(1)
        app.update()
    finally:
        app.destroy()


def test_geometry_animation_reuses_frames(monkeypatch):
    from metan import Params, studies
    from metan.app.main import App

    series = studies.run_geometry_series(Params(NMAX=40), "DOOK", [19, 20, 21])
    app = App("light")
    try:
        app.show_page("Анимация геометрии")
        app.update()
        page = app.page
        page.series = series
        calls = []
        draw = page.canvas.draw

        def record_draw():
            calls.append(page.slider.get())
            draw()

        monkeypatch.setattr(page.canvas, "draw", record_draw)
        for index in (0, 1, 2, 0, 1, 2):
            page.slider.set(index)
            page.refresh()
        assert calls == [0, 1, 2]
        assert "21 мм" in page.frame_lbl.cget("text")

        page.style_var.set("Изолинии")
        page.refresh()
        assert calls == [0, 1, 2, 2]
        page.toggle()
        assert page.playing
        app.show_page("Поля")
        app.update()
        assert not page.playing
    finally:
        app.destroy()


def test_sidebar_estimates_latest_parameters(monkeypatch):
    from threading import Event

    from metan import Params, convergence
    from metan.app.main import App

    started = Event()
    release = Event()
    estimates = []

    def estimate(params):
        estimates.append(params.ALFA)
        if params.ALFA == 0.8:
            started.set()
            assert release.wait(5)
        return None

    monkeypatch.setattr(convergence, "estimate", estimate)
    monkeypatch.setattr(convergence, "reynolds", lambda _params: 42.0)
    app = App("light")
    try:
        sidebar = app.sidebar
        if sidebar._preview_job is not None:
            sidebar.after_cancel(sidebar._preview_job)
            sidebar._preview_job = None
        sidebar._node_cost = 1e-8
        shown = []
        monkeypatch.setattr(sidebar, "show_reynolds", shown.append)

        sidebar._estimate_iters(Params(ALFA=0.8))
        assert started.wait(5)
        sidebar._estimate_iters(Params(ALFA=0.9))
        sidebar._estimate_iters(Params(ALFA=1.1))
        release.set()

        deadline = time.monotonic() + 5
        while not shown and time.monotonic() < deadline:
            app.update()
            time.sleep(0.01)
        assert estimates == [0.8, 1.1]
        assert shown == [42.0]
    finally:
        release.set()
        app.destroy()
