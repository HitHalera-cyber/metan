"""Десктопная программа Metan (оформление «Инженерный пульт», CustomTkinter)."""


def main(mode=None):
    import threading

    from . import config
    from .splash import run_splash

    # Numba компилирует ядро также в фоновых потоках. В Windows стек
    # потока по умолчанию составляет только 1 МБ.
    try:
        threading.stack_size(64 * 1024 * 1024)
    except (ValueError, RuntimeError):
        pass
    cfg = config.load()
    run_splash("city", mode=mode or cfg.get("mode", "light"))
    from .main import main as _main
    return _main(mode, cfg)
