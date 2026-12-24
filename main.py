import os
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core.paths import DATA  # noqa: E402

if sys.stdout is None or sys.platform == "win32":     # pythonw'da konsol yo'q: jurnal faylga
    LOG = DATA / "jurnal.txt"
    try:
        if LOG.exists() and LOG.stat().st_size > 2_000_000:
            LOG.replace(DATA / "jurnal_eski.txt")
        sys.stdout = sys.stderr = open(LOG, "a", encoding="utf-8", buffering=1)
    except OSError:
        sys.stdout = sys.stderr = open(os.devnull, "w")


def main():
    from PySide6.QtWidgets import QApplication
    second = False
    if sys.platform == "win32":
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        main.mutex = k32.CreateMutexW(None, False, "OfisNazorat_bitta_nusxa")
        second = ctypes.get_last_error() == 183
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("OfisNazorat")
    app = QApplication(sys.argv)
    from ui import theme
    from core.db import peek
    theme.apply(app, peek("theme"), peek("lang"))
    app.setWindowIcon(theme.app_icon())
    from core.i18n import tr
    from ui.widgets import Ask
    if second:
        Ask.info(None, tr("Dastur allaqachon ochiq"), tr("Ofis Nazorat ishlab turibdi. Uni pastdagi panelda toping."))
        return 0
    from core.db import DB
    from core.engine import Engine
    from ui.window import Main
    engine = Engine(DB())
    engine.sync_cameras()
    w = Main(engine)
    engine.start()
    w.showMaximized()
    return app.exec()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        if sys.platform == "win32":
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, "Dastur ochilmadi. Sababi shu faylda:\n" + str(DATA / "jurnal.txt"),
                                             "Ofis Nazorat", 16)
        sys.exit(1)
