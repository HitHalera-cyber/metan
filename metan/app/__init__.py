"""Десктопная программа Metan (оформление «Инженерный пульт», CustomTkinter)."""


def main(mode=None):
    from . import config
    from .splash import run_splash

    cfg = config.load()
    run_splash("city", mode=mode or cfg.get("mode", "light"))
    from .main import main as _main
    return _main(mode, cfg)
