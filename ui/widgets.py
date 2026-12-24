import time

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QApplication, QDialog, QFrame, QLabel, QTableWidget, QTableWidgetItem, QToolTip,
                               QVBoxLayout, QWidget)

from core.i18n import tr

from . import theme as T


class DayBar(QWidget):
    """Bir kunlik lenta: yashil ishladi, qizil ishlamadi, sariq tushlik, kulrang ko'rinmadi"""

    def __init__(self, rep=None, h1=None, h2=None):
        super().__init__()
        self.setMinimumHeight(44)
        self.setMouseTracking(True)
        self.rep, self.h1, self.h2 = rep, h1, h2

    def set(self, rep):
        self.rep = rep
        self.update()

    def _range(self):
        d0 = time.mktime(time.strptime(self.rep["day"], "%Y-%m-%d"))
        a = min(self.h1 if self.h1 is not None else 8, int((self.rep["first"] - d0) // 3600))
        b = max(self.h2 if self.h2 is not None else 19, int(-(-(self.rep["last"] - d0) // 3600)))
        return d0, a, max(b, a + 1)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, bh = self.width(), self.height() - 18
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T.NODATA))
        p.drawRoundedRect(QRectF(0, 0, w, bh), 5, 5)
        if not self.rep:
            return
        d0, a, b = self._range()
        X = lambda t: (t - d0 - a * 3600) / ((b - a) * 3600) * w  # noqa: E731
        p.fillRect(QRectF(X(self.rep["first"]), 0, X(self.rep["last"]) - X(self.rep["first"]), bh), QColor(T.GAP))
        for s in self.rep["segs"]:
            p.fillRect(QRectF(X(s["start"]), 0, max(1, X(s["end"]) - X(s["start"])), bh), QColor(T.STATE[s["state"]][1]))
        p.setPen(QColor(T.MUTED))
        p.setFont(T.mono(10))
        step = max(1, round((b - a) * 46 / max(1, w)))
        for h in range(a, b + 1, step):
            x = (h - a) / (b - a) * w
            p.drawText(QRectF(min(max(0, x - 20), w - 40), bh + 3, 40, 14),
                       Qt.AlignLeft if h == a else Qt.AlignRight if h == b else Qt.AlignHCenter, f"{h:02d}:00")

    def mouseMoveEvent(self, ev):
        if not self.rep:
            return
        d0, a, b = self._range()
        t = d0 + a * 3600 + ev.position().x() / max(1, self.width()) * (b - a) * 3600
        txt = ""
        for s in self.rep["segs"]:
            if s["start"] <= t <= s["end"]:
                txt = (f"{T.STATE[s['state']][0]}: {time.strftime('%H:%M', time.localtime(s['start']))}-"
                       f"{time.strftime('%H:%M', time.localtime(s['end']))} ({T.dur(s['end'] - s['start'], True)})")
        if not txt and self.rep["first"] < t < self.rep["last"]:
            txt = tr("Ko'rinmadi")
        QToolTip.showText(ev.globalPosition().toPoint(), txt, self) if txt else QToolTip.hideText()


class BarChart(QWidget):
    """Kunlar bo'yicha ustunlar: ishladi + ishlamadi (soat)"""

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(170)
        self.setMouseTracking(True)
        self.reps = []

    def set(self, reps):
        self.reps = reps[-31:]
        self.update()

    def _geom(self):
        n = max(1, len(self.reps))
        step = min(70, (self.width() - 40) / n)
        return step, min(34, step * .62)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        H = self.height() - 22
        top = max([4 * 3600] + [r["work"] + r["idle"] for r in self.reps]) * 1.08
        p.setFont(T.mono(10))
        g = 2 if top > 4 * 3600 * 1.2 else 1
        for h in range(0, int(top // 3600) + 1, g):
            y = H - h * 3600 / top * (H - 6)
            p.setPen(QColor(T.LINE))
            p.drawLine(34, int(y), self.width(), int(y))
            p.setPen(QColor(T.MUTED))
            p.drawText(QRectF(0, y - 8, 28, 16), Qt.AlignRight | Qt.AlignVCenter, tr("{h}s", h=h))
        step, bw = self._geom()
        for i, r in enumerate(self.reps):
            x = 40 + i * step + (step - bw) / 2
            y = H
            for k in ("work", "idle"):
                h = r[k] / top * (H - 6)
                if h > .5:
                    p.fillRect(QRectF(x, y - h, bw, h), QColor(T.STATE[k][1]))
                    y -= h + 1.5
            p.setPen(QColor(T.MUTED))
            if step > 24 or i % 3 == 0:
                p.drawText(QRectF(x - 14, H + 5, bw + 28, 14), Qt.AlignCenter, f"{r['day'][8:]}.{r['day'][5:7]}")

    def mouseMoveEvent(self, ev):
        step, _ = self._geom()
        i = int((ev.position().x() - 40) // step)
        if 0 <= i < len(self.reps):
            r = self.reps[i]
            QToolTip.showText(ev.globalPosition().toPoint(),
                              f"{r['day']}\n{tr('Ishladi')}: {T.dur(r['work'], True)}\n{tr('Ishlamadi')}: {T.dur(r['idle'], True)}", self)
        else:
            QToolTip.hideText()


def table(headers, stretch=0):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(40)
    t.setShowGrid(False)
    t.setAlternatingRowColors(True)
    t.setSelectionBehavior(QTableWidget.SelectRows)
    t.setSelectionMode(QTableWidget.SingleSelection)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.setFocusPolicy(Qt.StrongFocus)            # strelkalar qatorlar bo'ylab yursin
    t.setTabKeyNavigation(False)
    h = t.horizontalHeader()
    h.setHighlightSections(False)
    h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    h.setSectionResizeMode(h.ResizeMode.ResizeToContents)
    h.setSectionResizeMode(stretch, h.ResizeMode.Stretch)
    return t


def cell(text, color=None, data=None):
    i = QTableWidgetItem(str(text))
    if color:
        i.setForeground(QColor(color))
    if data is not None:
        i.setData(Qt.UserRole, data)
    return i


def kpi(title, value, color=None):
    v = T.label(value, "num")
    if color:
        v.setStyleSheet(f"color:{color}")
    f = T.card(T.label(title, "muted"), v, spacing=2, margin=12)
    f.value = v
    return f


class Ask(QDialog):
    """Tasdiq yoki xabar oynasi"""

    def __init__(self, parent, title, text, ok=None, cancel=None, danger=False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(400)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(12)
        lay.addWidget(T.label(title, "h2"))
        lay.addWidget(T.label(text, wrap=True))
        b = [None]
        if cancel:
            b.append(T.button(cancel, self.reject))
        b.append(T.button(ok or tr("Tushunarli"), self.accept, "danger" if danger else "primary"))
        lay.addLayout(T.row(*b))

    @classmethod
    def info(cls, parent, title, text):
        cls(parent, title, text).exec()

    @classmethod
    def confirm(cls, parent, title, text, ok, danger=True):
        return cls(parent, title, text, ok, tr("Bekor qilish"), danger).exec() == QDialog.Accepted


class Toast(QFrame):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("card")
        self.l = QLabel()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 11, 16, 11)
        lay.addWidget(self.l)
        self.t = QTimer(self, singleShot=True)
        self.t.timeout.connect(self.hide)
        self.hide()

    def show_text(self, text, color=None, ms=5000):
        self.l.setText(text)
        self.setStyleSheet(f"QFrame#card{{border:1px solid {color or T.GREEN};background:{T.CARD};}}")
        self.adjustSize()
        self.move(self.parent().width() - self.width() - 20, self.parent().height() - self.height() - 20)
        self.show()
        self.raise_()
        self.t.start(ms)


class ClickFrame(QFrame):
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, ev):
        self.clicked.emit()


def busy(fn):
    """Kutish kursori bilan bajarish"""
    QApplication.setOverrideCursor(Qt.WaitCursor)
    try:
        return fn()
    finally:
        QApplication.restoreOverrideCursor()
