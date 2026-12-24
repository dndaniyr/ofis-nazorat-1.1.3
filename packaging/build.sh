#!/usr/bin/env bash
# Linux'da Windows uchun bitta o'rnatuvchi fayl yig'adi: dist/OfisNazorat_Setup_<versiya>.exe
# Kerak / needs: python3 + pip, go, makensis (nsis), curl, unzip
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
VERSION=$(tr -d '[:space:]' < "$ROOT/VERSION")
PY=3.12.8
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
I=$W/inst; S=$I/python/Lib/site-packages
mkdir -p "$I/app" "$ROOT/dist"

python3 "$ROOT/tools/get_models.py"

echo "== Python $PY"
curl -fsSL -o "$W/py.zip" "https://api.nuget.org/v3-flatcontainer/python/$PY/python.$PY.nupkg"
unzip -qo "$W/py.zip" 'tools/*' -d "$W/nug"
cp -r "$W/nug/tools" "$I/python"
rm -rf "$I"/python/{include,libs,Tools} "$I"/python/Lib/{test,idlelib,ensurepip,tkinter,turtledemo,lib2to3,site-packages}
mkdir -p "$S"

echo "== Kutubxonalar"
# pip platforma shartlarini o'zi ishlayotgan tizim bo'yicha baholaydi, shuning uchun Windows qatorlari qo'lda tanlanadi
grep -v 'sys_platform != "win32"' "$ROOT/requirements.txt" | sed 's/;.*//' > "$W/req.txt"
python3 -m pip download -q --no-deps --only-binary=:all: --platform win_amd64 --python-version 3.12 -d "$W/whl" -r "$W/req.txt"
for w in "$W"/whl/*.whl; do unzip -qo "$w" -d "$S"; done
( cd "$S/PySide6"; shopt -s nullglob           # ishlatilmaydigan Qt qismlari
  rm -rf qml metatypes typesystems include glue support translations examples resources *.pyi Qt6Quick* Qt6Qml* QtQuick* \
    QtQml* Qt6Designer* QtDesigner* Qt6Test* QtTest* Qt6Sql* QtSql* Qt6Help* QtHelp* Qt6OpenGL* QtOpenGL* Qt6Labs* \
    Qt6Lottie* Qt6VirtualKeyboard* Qt6UiTools* QtUiTools* designer.exe assistant.exe linguist.exe l*.exe qml*.exe \
    balsam*.exe svgtoqml.exe uic.exe rcc.exe *.lib \
    plugins/{qmltooling,qmllint,sqldrivers,designer,qmlls,scxmldatamodel,platforminputcontexts} )
find "$S" -name '*.pyi' -delete
find "$S" -type d -name tests -prune -exec rm -rf {} +

echo "== Dastur"
cp -r "$ROOT"/{main.py,core,ui,assets} "$I/app/"
find "$I/app" -name __pycache__ -prune -exec rm -rf {} +
cp "$ROOT/THIRD_PARTY.txt" "$I/LITSENZIYALAR.txt"
cp -r "$ROOT/packaging/launcher" "$W/go"
( cd "$W/go"
  go run github.com/akavel/rsrc@v0.10.2 -arch amd64 -ico "$ROOT/assets/icon.ico" -o rsrc_windows_amd64.syso
  GOOS=windows GOARCH=amd64 go build -trimpath -ldflags "-H windowsgui -s -w" -o "$I/OfisNazorat.exe" . )

echo "== O'rnatuvchi (bir necha daqiqa)"
OUT="$ROOT/dist/OfisNazorat_Setup_$VERSION.exe"
makensis -V2 "-DROOT=$ROOT" "-DINST=$I" "-DOUT=$OUT" "-DVERSION=$VERSION" "$ROOT/packaging/installer.nsi"
( cd "$ROOT/dist" && sha256sum "$(basename "$OUT")" )
