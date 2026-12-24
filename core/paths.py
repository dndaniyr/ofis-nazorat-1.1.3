import os
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent.parent
ASSETS = APP_DIR / "assets"
MODELS = ASSETS / "models"


def _data_dir() -> Path:
    env = os.environ.get("OFISNAZORAT_DATA")
    if env:
        return Path(env)
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "OfisNazoratData"
    return Path.home() / ".ofisnazorat"


DATA = _data_dir()
PHOTOS = DATA / "rasmlar"
SNAPS = DATA / "kadrlar"
SAMPLES = DATA / "namunalar"
for _d in (DATA, PHOTOS, SNAPS, SAMPLES):
    _d.mkdir(parents=True, exist_ok=True)
