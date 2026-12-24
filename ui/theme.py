from types import SimpleNamespace

from PySide6.QtCore import QLocale, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QImage, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from core.i18n import lang, set_lang, tr
from core.paths import ASSETS

# ranglar mavzuga bog'liq: setup() ularni shu modul nomlariga yozadi (T.GREEN, T.CARD ...)
DARK = dict(
    BG="#0B0F0D", PANEL="#101613", CARD="#151D19", LINE="#24302A", TXT="#E8F0EB", MUTED="#8A9A91",
    GREEN="#2BFF88", RED="#FF4456", AMBER="#FFC145", GRAY="#6B7A72", SOFT="#FF7684",
    HOVER="#1B2620", ON="#14261C", ONLINE="#1F4A33", OFF="#55615B", OFFLINE="#1B2420",
    ONGREEN="#04140B", GREEN2="#6BFFAC", GREENOFF="#1D5A39", ONOFF="#0B2416", REDBG="#2A1518",
    FIELD="#0D1310", PICK="#1F6B44", ROWON="#1A3325", ROWLINE="#1B2520", ALT="#121915", TICKLINE="#3B4A42",
    SCROLL="#2E3D35", NODATA="#2A332E", GAP="#46544C", NOSEE="#5B6B62", NOPIC="#22302A", TICK="check.png")
LIGHT = dict(
    BG="#F2F5F3", PANEL="#FFFFFF", CARD="#FFFFFF", LINE="#D5DED9", TXT="#15211B", MUTED="#5A6A62",
    GREEN="#0A8246", RED="#CF2537", AMBER="#9A5B00", GRAY="#66756D", SOFT="#CF2537",
    HOVER="#EDF4F0", ON="#E3F4EA", ONLINE="#A9D9BF", OFF="#9AA8A0", OFFLINE="#E3E9E5",
    ONGREEN="#FFFFFF", GREEN2="#0B9651", GREENOFF="#A6CFB9", ONOFF="#F4FAF6", REDBG="#FCECEE",
    FIELD="#FFFFFF", PICK="#A9DDC1", ROWON="#DDF1E6", ROWLINE="#E8EEEA", ALT="#F7FAF8", TICKLINE="#A9B8B0",
    SCROLL="#BECAC3", NODATA="#E4EAE6", GAP="#B4C0B9", NOSEE="#97A59D", NOPIC="#DDE5E0", TICK="check_light.png")
VID = SimpleNamespace(**DARK)          # video ustidagi yozuv va ramkalar har ikki mavzuda bir xil
VSTATE = {"work": VID.GREEN, "idle": VID.RED, "lunch": VID.AMBER, "away": VID.GRAY}
UI_FONT, MONO = "Onest", "JetBrains Mono"
LOCALE = {"uz": (QLocale.Uzbek, QLocale.LatinScript, QLocale.Uzbekistan),
          "ru": (QLocale.Russian, QLocale.CyrillicScript, QLocale.Russia),
          "en": (QLocale.English, QLocale.LatinScript, QLocale.UnitedKingdom)}
STATE, C = {}, dict(DARK)
globals().update(C)


QSS = """
* {{ font-family:'{UI_FONT}','Segoe UI',sans-serif; font-size:13px; color:{TXT}; outline:none; }}
QMainWindow, QDialog, QWidget#page {{ background:{BG}; }}
QWidget#side {{ background:{PANEL}; border-right:1px solid {LINE}; }}
QFrame#card {{ background:{CARD}; border:1px solid {LINE}; border-radius:10px; }}
QLabel {{ background:transparent; }}
QLabel#h1 {{ font-size:22px; font-weight:700; }}
QLabel#h2 {{ font-size:15px; font-weight:600; }}
QLabel#muted {{ color:{MUTED}; }}
QLabel#num {{ font-size:22px; font-weight:700; }}
QPushButton {{ background:{CARD}; border:1px solid {LINE}; border-radius:8px; padding:8px 14px; }}
QPushButton:hover {{ border-color:{GREEN}; background:{HOVER}; }}
QPushButton:focus {{ border-color:{GREEN}; }}
QPushButton:disabled {{ color:{OFF}; border-color:{OFFLINE}; }}
QPushButton#primary {{ background:{GREEN}; color:{ONGREEN}; border-color:{GREEN}; font-weight:600; }}
QPushButton#primary:hover {{ background:{GREEN2}; }}
QPushButton#primary:disabled {{ background:{GREENOFF}; color:{ONOFF}; border-color:{GREENOFF}; }}
QPushButton#danger {{ color:{RED}; }}
QPushButton#danger:hover {{ border-color:{RED}; background:{REDBG}; }}
QPushButton#nav {{ text-align:left; padding:11px 14px; border:1px solid transparent; background:transparent; color:{MUTED};
  font-weight:500; }}
QPushButton#fold {{ padding:0; border:1px solid {LINE}; border-radius:7px; background:{CARD}; color:{MUTED}; font-size:17px; }}
QPushButton#fold:hover {{ color:{GREEN}; border-color:{GREEN}; }}
QPushButton#nav:hover {{ color:{TXT}; background:{HOVER}; }}
QPushButton#nav:checked {{ color:{GREEN}; background:{ON}; border-color:{ONLINE}; }}
QPushButton#mini {{ border-radius:7px; padding:6px 7px; background:transparent; border:1px solid transparent; color:{MUTED};
  font-size:12px; }}
QPushButton#mini:hover {{ color:{TXT}; background:{HOVER}; }}
QPushButton#mini:checked {{ color:{GREEN}; background:{ON}; border-color:{ONLINE}; }}
QPushButton#seg {{ border-radius:7px; padding:7px 13px; background:transparent; border:1px solid transparent; color:{MUTED}; }}
QPushButton#seg:hover {{ color:{TXT}; }}
QPushButton#seg:checked {{ background:{GREEN}; color:{ONGREEN}; font-weight:600; }}
QLineEdit, QComboBox, QSpinBox, QTimeEdit, QDateEdit, QPlainTextEdit {{ background:{FIELD}; border:1px solid {LINE};
  border-radius:8px; padding:7px 10px; selection-background-color:{PICK}; selection-color:{TXT}; min-height:20px; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QTimeEdit:focus, QDateEdit:focus, QPlainTextEdit:focus {{ border-color:{GREEN}; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border:none; width:26px; }}
QComboBox::down-arrow, QDateEdit::down-arrow {{ image:url({DOWN}); width:12px; height:12px; }}
QComboBox QAbstractItemView {{ background:{CARD}; border:1px solid {LINE}; selection-background-color:{ROWON};
  selection-color:{TXT}; }}
QSpinBox::up-button, QSpinBox::down-button, QTimeEdit::up-button, QTimeEdit::down-button {{ width:0; }}
QCheckBox {{ spacing:9px; background:transparent; }}
QCheckBox::indicator, QListWidget::indicator {{ width:18px; height:18px; border:1px solid {TICKLINE}; border-radius:5px; background:{FIELD}; }}
QCheckBox::indicator:hover, QListWidget::indicator:hover {{ border-color:{GREEN}; }}
QCheckBox::indicator:checked, QListWidget::indicator:checked {{ background:{GREEN}; border-color:{GREEN}; image:url({CHECK}); }}
QListWidget, QTableWidget {{ outline:0; background:{CARD}; border:1px solid {LINE}; border-radius:10px; gridline-color:{LINE};
  alternate-background-color:{ALT}; }}
QListWidget::item {{ padding:7px 8px; }}
QListWidget::item:hover, QListWidget::item:selected {{ background:{ROWON}; color:{TXT}; }}
QTableWidget::item {{ padding:6px 8px; border-bottom:1px solid {ROWLINE}; }}
QTableWidget::item:selected {{ background:{ROWON}; color:{TXT}; }}
QHeaderView::section {{ background:{PANEL}; color:{MUTED}; border:none; border-bottom:1px solid {LINE}; padding:9px 8px; font-weight:500; }}
QHeaderView, QTableCornerButton::section {{ background:{PANEL}; border:none; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background:transparent; border:none; }}
QScrollBar:vertical {{ background:transparent; width:10px; margin:2px; }}
QScrollBar::handle:vertical {{ background:{SCROLL}; border-radius:3px; min-height:30px; }}
QScrollBar:horizontal {{ background:transparent; height:10px; margin:2px; }}
QScrollBar::handle:horizontal {{ background:{SCROLL}; border-radius:3px; min-width:30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width:0; height:0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background:transparent; }}
QSlider::groove:horizontal {{ height:4px; background:{LINE}; border-radius:2px; }}
QSlider::sub-page:horizontal {{ background:{GREEN}; border-radius:2px; }}
QSlider::handle:horizontal {{ width:16px; height:16px; margin:-6px 0; border-radius:8px; background:{TXT}; }}
QToolTip {{ background:{CARD}; color:{TXT}; border:1px solid {LINE}; padding:5px; }}
QMenu {{ background:{CARD}; border:1px solid {LINE}; }}
QMenu::item {{ padding:7px 18px; }} QMenu::item:selected {{ background:{ROWON}; color:{TXT}; }}
QCalendarWidget QAbstractItemView {{ background:{CARD}; selection-background-color:{GREEN}; selection-color:{ONGREEN}; }}
QCalendarWidget QWidget#qt_calendar_navigationbar {{ background:{PANEL}; }}
QCalendarWidget QToolButton {{ background:transparent; padding:4px 8px; }}
"""


def setup(app, theme="dark", language="uz"):
    """Mavzu va tilni qo'yish. Ochiq oynalar buni bilmaydi, ular qayta quriladi"""
    light = theme == "light"
    C.update(LIGHT if light else DARK)
    globals().update(C)
    set_lang(language)
    QLocale.setDefault(QLocale(*LOCALE[lang()]))
    STATE.update(work=(tr("Ishlayapti"), C["GREEN"]), idle=(tr("Ishlamayapti"), C["RED"]), lunch=(tr("Tushlikda"), C["AMBER"]),
                 away=(tr("Ko'rinmayapti"), C["GRAY"]))
    app.styleHints().setColorScheme(Qt.ColorScheme.Light if light else Qt.ColorScheme.Dark)     # sarlavha va taqvim ham
    app.setStyleSheet(QSS.format(**C, UI_FONT=UI_FONT, DOWN=(ASSETS / "down.png").as_posix(),
                                 CHECK=(ASSETS / C["TICK"]).as_posix()))


def apply(app, theme="dark", language="uz"):
    for f in ("Onest.ttf", "JetBrainsMono.ttf"):
        QFontDatabase.addApplicationFont(str(ASSETS / "fonts" / f))
    app.setStyle("Fusion")
    app.setFont(QFont(UI_FONT, 10))
    setup(app, theme, language)


def theme_icon(sun):
    """Quyosh yoki oy belgisi"""
    pm = QPixmap(48, 48)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(24, 24)
    if sun:
        p.setPen(QPen(QColor(C["MUTED"]), 4, Qt.SolidLine, Qt.RoundCap))
        p.drawEllipse(QPointF(0, 0), 8, 8)
        for _ in range(8):
            p.drawLine(0, -15, 0, -19)
            p.rotate(45)
    else:
        a, b = QPainterPath(), QPainterPath()
        a.addEllipse(QPointF(0, 0), 16, 16)
        b.addEllipse(QPointF(8, -6), 14, 14)
        p.fillPath(a.subtracted(b), QColor(C["MUTED"]))
    p.end()
    return QIcon(pm)


def mono(px, bold=False):
    f = QFont(MONO)
    f.setPixelSize(max(8, int(px)))
    f.setBold(bold)
    return f


def dur(sec, short=False):
    """soniya -> 1:02:03 yoki '1 s 02 d'"""
    sec = int(max(0, sec or 0))
    h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
    if short:
        return tr("{h} soat {m} daq", h=h, m=f"{m:02d}") if h else tr("{m} daq", m=m) if m else tr("{s} son", s=s)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def label(text="", name=None, wrap=False):
    w = QLabel(text)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def button(text, slot=None, name=None, tip=None):
    b = QPushButton(text)
    b.setCursor(Qt.PointingHandCursor)
    if name:
        b.setObjectName(name)
    if slot:
        b.clicked.connect(lambda *_: slot())
    if tip:
        b.setToolTip(tip)
    return b


def card(*widgets, horizontal=False, margin=14, spacing=8):
    f = QFrame()
    f.setObjectName("card")
    lay = (QHBoxLayout if horizontal else QVBoxLayout)(f)
    lay.setContentsMargins(margin, margin, margin, margin)
    lay.setSpacing(spacing)
    for w in widgets:
        lay.addWidget(w) if isinstance(w, QWidget) else lay.addLayout(w)
    return f


def row(*items, spacing=8):
    lay = QHBoxLayout()
    lay.setSpacing(spacing)
    lay.setContentsMargins(0, 0, 0, 0)
    for w in items:
        if w is None:
            lay.addStretch(1)
        elif isinstance(w, QWidget):
            lay.addWidget(w)
        else:
            lay.addLayout(w)
    return lay


def clear(lay):
    while lay.count():
        it = lay.takeAt(0)
        if it.widget():
            it.widget().hide()
            it.widget().deleteLater()
        elif it.layout():
            clear(it.layout())


def to_pixmap(bgr):
    h, w = bgr.shape[:2]
    return QPixmap.fromImage(QImage(bgr.tobytes(), w, h, w * 3, QImage.Format_BGR888))


def rounded(pix, size, radius=8):
    out = QPixmap(size * 2, size * 2)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, size * 2, size * 2), radius * 2, radius * 2)
    p.setClipPath(path)
    if pix is None or pix.isNull():
        p.fillRect(out.rect(), QColor(C["NOPIC"]))
        p.setPen(QPen(QColor(C["MUTED"]), 5))
        c = size
        p.drawEllipse(QRectF(c - size * .3, size * .45, size * .6, size * .6))
        p.drawArc(QRectF(c - size * .6, size * 1.25, size * 1.2, size * 1.2), 0, 180 * 16)
    else:
        s = pix.scaled(size * 2, size * 2, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        p.drawPixmap((size * 2 - s.width()) // 2, (size * 2 - s.height()) // 2, s)
    p.end()
    out.setDevicePixelRatio(2)
    return out


class Thumbs:
    """Xodim rasmlari keshi"""

    def __init__(self, db):
        self.db, self.c = db, {}

    def get(self, eid):
        if eid not in self.c:
            ph = self.db.photos(eid)
            pm = QPixmap(ph[0]["path"]) if ph else QPixmap()
            self.c[eid] = pm
        return self.c[eid]

    def drop(self, eid=None):
        self.c.clear() if eid is None else self.c.pop(eid, None)


def app_icon():
    return QIcon(str(ASSETS / "icon.png"))
