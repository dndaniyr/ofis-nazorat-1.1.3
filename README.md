# Ofis Nazorat

**English** | [O'zbekcha](README.uz.md) | [Русский](README.ru.md)

A Windows app that watches office cameras, recognizes your staff and tracks how long each person works. Everything runs on your own computer: no cloud, no account.

![Live view](docs/live_dark_en.png)

## Features

- **Cameras:** webcam, IP camera, DVR (RTSP), phone (IP Webcam app) or a video file.
- **Staff recognition** from a few photos of each person.
- **Time tracking:** arrival, leaving, working, idle and lunch time, with a daily timeline and Excel export.
- **Three ways to decide who is working:** by your own example photos and videos, by a marked desk, or automatically (a person at a computer).
- **Object detection:** 365 kinds of objects. Show staff only, everything, or a chosen list.
- **Events:** late arrivals, long idle time, unknown people with a snapshot.
- Uzbek, Russian and English. Dark and light themes.

## Install

Download `OfisNazorat_Setup_*.exe` from the repository's **Releases** page and run it. Windows 10 or 11, 64-bit. The installer isn't code-signed, so Windows may show a SmartScreen warning.

## Run from source

Python 3.12 on Windows:

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python tools/get_models.py
python main.py
```

`get_models.py` downloads about 240 MB of models from Hugging Face and checks their SHA-256. They are not stored in the repository.

## Build the installer

On Linux with `python3`, `go`, `nsis`, `curl` and `unzip`:

```
./packaging/build.sh
```

The result is `dist/OfisNazorat_Setup_<version>.exe`. On GitHub, pushing a tag such as `v1.1.3` builds it and attaches it to a release (`.github/workflows/build.yml`).

## Code layout

| Path | What it holds |
| --- | --- |
| `core/` | cameras, detection, recognition, time tracking, database |
| `ui/` | windows and pages (PySide6) |
| `core/texts_tr.py`, `core/objects_tr.py` | translations; source strings are Uzbek |
| `tools/`, `packaging/` | model download, installer |
| `tests/` | `python -m pytest tests` |

Code comments are in Uzbek.

## Privacy

Face data is biometric data. Before using the app, tell your staff, get their consent where the law requires it, and follow the rules of your country. Work time is an estimate made from video, so don't base decisions about people on it alone.

Photos, the database and the log stay in `%LOCALAPPDATA%\OfisNazoratData`. They are not encrypted, and camera passwords are stored there as plain text, so protect the Windows account.

## License

[MIT](LICENSE). Models, libraries and images have their own licenses: [THIRD_PARTY.txt](THIRD_PARTY.txt).
