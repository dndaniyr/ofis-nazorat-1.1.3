import sys

from .paths import APP_DIR

KEY, NAME = r"Software\Microsoft\Windows\CurrentVersion\Run", "OfisNazorat"


def set_autostart(on):
    if sys.platform != "win32":
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, NAME, 0, winreg.REG_SZ, f'"{APP_DIR.parent / "OfisNazorat.exe"}"')
        else:
            try:
                winreg.DeleteValue(k, NAME)
            except FileNotFoundError:
                pass
