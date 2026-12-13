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
